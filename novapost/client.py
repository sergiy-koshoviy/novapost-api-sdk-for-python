import logging
import os
import time
from typing import Any, Dict, Optional, List, Tuple

import requests

from .version import __version__

logger = logging.getLogger("novapost")

USER_AGENT = f"NovaPost-Python-SDK/{__version__}"


class NovaPostError(Exception):
    """Base exception for NovaPost SDK errors."""


class InvalidAPIKeyError(NovaPostError):
    """Raised when the NovaPost API key is missing or invalid."""


class APIRequestError(NovaPostError):
    """Raised when a request to NovaPost API fails for any reason."""


class JWTError(NovaPostError):
    """Raised when JWT token operations fail."""


class NovaPostClient:
    """
    NovaPost API client with JWT authentication support.

    Usage:

    ```python
    from novapost import NovaPostClient

    client = NovaPostClient(api_key=\"YOUR_KEY\")
    areas = client.list_areas()

    # Or using environment variables
    client = NovaPostClient.from_env()
    ```

    You can also use it as a context manager to ensure resources are cleaned up:

    ```python
    from novapost import NovaPostClient

    with NovaPostClient.from_env() as client:
        cities = client.list_cities(area_ref=\"some-area-id\")
    ```
    """

    def __init__(
        self,
        api_key: str,
        base_url: Optional[str] = None,
        timeout: int = 10,
        session: Optional[requests.Session] = None,
        api_version: str = "v.1.0",
        mode: str = "sandbox",
        auto_refresh_jwt: bool = True,
    ) -> None:
        """
        Initialize NovaPost client.
        
        Args:
            api_key: API key for authentication
            base_url: Base URL for API (defaults based on mode)
            timeout: Request timeout in seconds
            session: Optional requests.Session to use
            api_version: API version (default: "v.1.0")
            mode: 'sandbox' or 'live' (default: 'sandbox')
            auto_refresh_jwt: Automatically refresh JWT token when expired (default: True)
        """
        if not api_key:
            raise InvalidAPIKeyError("A NovaPost API key is required")
        if mode not in ("sandbox", "live"):
            raise ValueError("mode must be 'sandbox' or 'live'")
        self.api_key = api_key
        self.mode = mode
        self.auto_refresh_jwt = auto_refresh_jwt
        
        # Set default base URL based on mode if not provided
        if base_url is None:
            if mode == "sandbox":
                base_url = "https://api-stage.novapost.com/v.1.0"
            else:  # live
                base_url = "https://api.novapost.com/v.1.0"
        
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.api_version = api_version
        self._external_session = session is not None
        self._session = session or requests.Session()
        
        # JWT token management
        self._jwt_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._token_expires_at: Optional[float] = None
        
        # Endpoint paths - based on new API documentation
        self.endpoints = {
            "auth_login": "/clients/authorization",
            "auth_refresh": "/clients/authorization",  # Same endpoint as login
            "divisions": "/divisions",
        }

    @classmethod
    def from_env(cls, mode: Optional[str] = None) -> "NovaPostClient":
        """
        Create a client using environment variables.
        
        Args:
            mode: 'sandbox' or 'live' (if None, uses NOVAPOST_MODE env var or defaults to 'sandbox')
        
        Environment variables:
            NOVAPOST_MODE: 'sandbox' or 'live' (default: 'sandbox')
            NOVAPOST_API_KEY: API key (legacy, for backward compatibility)
            NOVAPOST_API_BASE_URL: Base URL (legacy, for backward compatibility - optional)
            NOVAPOST_SANDBOX_API_KEY: Sandbox API key
            NOVAPOST_SANDBOX_BASE_URL: Sandbox base URL (optional, defaults based on mode)
            NOVAPOST_LIVE_API_KEY: Live API key
            NOVAPOST_LIVE_BASE_URL: Live base URL (optional, defaults based on mode)
            
        Note: Base URLs are automatically determined by mode. Only set base URL env vars
        if you need to override the default URLs.
        """
        if mode is None:
            mode = os.getenv("NOVAPOST_MODE", "sandbox")
        
        # Support new mode-based environment variables
        if mode == "sandbox":
            api_key = os.getenv("NOVAPOST_SANDBOX_API_KEY") or os.getenv("NOVAPOST_API_KEY")
            base_url = os.getenv("NOVAPOST_SANDBOX_BASE_URL")
        else:  # live
            api_key = os.getenv("NOVAPOST_LIVE_API_KEY") or os.getenv("NOVAPOST_API_KEY")
            base_url = os.getenv("NOVAPOST_LIVE_BASE_URL") or os.getenv("NOVAPOST_API_BASE_URL")
        
        if not api_key:
            raise InvalidAPIKeyError(
                f"NOVAPOST_{mode.upper()}_API_KEY or NOVAPOST_API_KEY environment variable is not set"
            )
        
        return cls(api_key=api_key, base_url=base_url, mode=mode)
    

    # ---- context manager / lifecycle -------------------------------------------

    def close(self) -> None:
        """Close underlying HTTP session if it was created by the client."""
        if not self._external_session and self._session is not None:
            self._session.close()

    def __enter__(self) -> "NovaPostClient":  # type: ignore[override]
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
        self.close()

    def __repr__(self) -> str:  # the key is never shown
        return f"<NovaPostClient mode={self.mode!r} base_url={self.base_url!r}>"

    def _redact(self, text: Any) -> str:
        """``text`` with the API key and the current JWT replaced, for errors and logs."""
        text = str(text)
        for secret in (self.api_key, self._jwt_token, self._refresh_token):
            if secret:
                text = text.replace(secret, "***")
        return text

    # ---- JWT token management ---------------------------------------------------

    def _get_jwt_token(self) -> Optional[str]:
        """
        Get JWT token, creating or refreshing as needed.
        
        Returns:
            JWT token string, or None if JWT is not required/available
        """
        # Check if we have a valid token (expires in more than 60 seconds)
        if self._jwt_token and self._token_expires_at:
            if time.time() < (self._token_expires_at - 60):
                return self._jwt_token
        
        # Token expired or doesn't exist - try to refresh first
        if self._refresh_token and self.auto_refresh_jwt:
            try:
                self.refresh_jwt_token()
                if self._jwt_token and self._token_expires_at:
                    # Verify the refreshed token is valid
                    if time.time() < (self._token_expires_at - 60):
                        return self._jwt_token
            except (JWTError, APIRequestError):
                # Refresh failed, will try to create new token
                self._refresh_token = None  # Clear invalid refresh token
                pass
        
        # Try to create new token using API key
        # This should always be attempted if we don't have a valid token
        try:
            self.create_jwt_token()
            if self._jwt_token and self._token_expires_at:
                # Verify the new token is valid
                if time.time() < (self._token_expires_at - 60):
                    return self._jwt_token
        except JWTError:
            # JWT creation failed - API may not require JWT
            pass
        
        # No valid JWT token available
        return None

    def create_jwt_token(self) -> Dict[str, Any]:
        """
        Create a new JWT token using the API key.
        
        Returns:
            Token response data
            
        Raises:
            JWTError: If JWT token creation fails and JWT is required
        """
        url = f"{self.base_url}{self.endpoints['auth_login']}"
        
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        
        # Try different query parameter formats for GET request
        param_configs = [
            {"apiKey": self.api_key},  # Most common format
            {"api_key": self.api_key},
            {"key": self.api_key},
        ]
        
        last_error = None
        for params in param_configs:
            try:
                # Make GET request with apiKey as query parameter. Never log the
                # parameters or the body: they hold the key and the token.
                response = self._session.get(
                    url, headers=headers, params=params, timeout=self.timeout
                )
                logger.debug("NovaPost JWT request: %s -> %s", url, response.status_code)
                
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except ValueError:
                        # Response is not JSON, might be plain text token
                        token_text = response.text.strip()
                        if token_text:
                            self._jwt_token = token_text
                            self._token_expires_at = time.time() + 3600  # Default 1 hour
                            return {"token": token_text}
                        continue
                    
                    # Extract token from various possible response formats
                    token = (
                        data.get("token") or 
                        data.get("access_token") or 
                        data.get("jwt") or
                        data.get("accessToken") or
                        data.get("data", {}).get("token") or
                        data.get("data", {}).get("access_token")
                    )
                    
                    if token:
                        self._jwt_token = token
                        self._refresh_token = (
                            data.get("refresh_token") or 
                            data.get("refreshToken") or
                            data.get("data", {}).get("refresh_token") or
                            data.get("data", {}).get("refreshToken")
                        )
                        
                        # Calculate expiration (default to 1 hour if not provided)
                        expires_in = (
                            data.get("expires_in") or 
                            data.get("expiresIn") or
                            data.get("data", {}).get("expires_in") or
                            3600
                        )
                        self._token_expires_at = time.time() + expires_in
                        
                        return data
                    else:
                        # Response was 200 but no token found - might not be a JWT endpoint
                        continue
                        
                elif response.status_code in (401, 403):
                    last_error = f"Authentication failed: {response.status_code} - {self._redact(response.text[:200])}"
                    continue  # Try next payload format
                elif response.status_code == 404:
                    # Endpoint doesn't exist - JWT might not be required
                    last_error = f"JWT endpoint not found (404): {url}"
                    break
                else:
                    last_error = f"Unexpected status {response.status_code}: {self._redact(response.text[:200])}"
                    continue

            except requests.RequestException as e:
                # The exception text carries the request URL, with the key in the query.
                last_error = f"Request exception: {type(e).__name__}"
                continue
        
        # If all attempts failed, log the error and raise JWTError
        # This ensures we know when JWT creation fails
        error_msg = f"Failed to create JWT token. Last error: {last_error}"
        logger.warning("%s (url: %s)", error_msg, url)
        raise JWTError(error_msg)

    def refresh_jwt_token(self) -> Dict[str, Any]:
        """
        Refresh the JWT token - uses the same auth_login endpoint.
        
        Returns:
            Token response data
            
        Raises:
            JWTError: If refresh fails
        """
        # Use the same endpoint as login (auth_login)
        return self.create_jwt_token()

    def save_jwt_token(self, token: str, refresh_token: Optional[str] = None, expires_in: int = 3600) -> None:
        """
        Save JWT token manually (useful for restoring from storage).
        
        Args:
            token: JWT token string
            refresh_token: Optional refresh token
            expires_in: Token expiration time in seconds (default: 3600)
        """
        self._jwt_token = token
        self._refresh_token = refresh_token
        self._token_expires_at = time.time() + expires_in

    # ---- low-level HTTP helpers -------------------------------------------------

    def _headers(self, use_jwt: bool = True) -> Dict[str, str]:
        """
        Get request headers.
        
        Args:
            use_jwt: Whether to use JWT token (default: True)
        
        Returns:
            Headers dictionary
        """
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        
        if use_jwt:
            token = self._get_jwt_token()
            if token:
                # Use JWT token directly without "Bearer" prefix
                headers["Authorization"] = token
            else:
                # Fallback to API key if JWT is not available
                headers["Authorization"] = self.api_key
        else:
            headers["Authorization"] = self.api_key
        
        return headers

    def _format_array_params(self, params: Dict[str, Any]) -> List[Tuple[str, str]]:
        """
        Format parameters, handling array parameters with [] notation.
        
        Args:
            params: Dictionary of parameters
            
        Returns:
            List of tuples for query string formatting
        """
        formatted_params = []
        for key, value in params.items():
            if isinstance(value, list):
                # For array parameters (keys ending with []), add each item separately
                if key.endswith("[]"):
                    for item in value:
                        formatted_params.append((key, str(item)))
                else:
                    # Regular list parameter - requests will handle it
                    for item in value:
                        formatted_params.append((key, str(item)))
            else:
                formatted_params.append((key, str(value)))
        return formatted_params
    
    def _build_query_string(self, params: List[Tuple[str, str]]) -> str:
        """
        Build query string preserving [] brackets without URL encoding.
        
        Args:
            params: List of (key, value) tuples
            
        Returns:
            Query string with preserved brackets (e.g., countryCodes[]=UA)
        """
        from urllib.parse import quote
        parts = []
        for key, value in params:
            # Preserve [] in key names without encoding
            if key.endswith("[]"):
                # For array parameters, encode the base key but keep [] unencoded
                base_key = key[:-2]  # Remove "[]"
                # Encode base key (handles special chars but not brackets)
                encoded_base = quote(base_key, safe='')
                # Append brackets without encoding - they should appear as [] in URL
                encoded_key = f"{encoded_base}[]"
                # Encode the value
                encoded_value = quote(str(value), safe='')
                parts.append(f"{encoded_key}={encoded_value}")
            else:
                # Regular encoding for other parameters
                parts.append(f"{quote(key, safe='')}={quote(str(value), safe='')}")
        return "&".join(parts)

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None, use_jwt: bool = True) -> Any:
        """
        Make a GET request to the API.
        
        Args:
            path: API endpoint path
            params: Optional query parameters
            use_jwt: Whether to use JWT authentication (default: True)
        """
        base_url = f"{self.base_url}{path}"
        
        # Format array parameters correctly
        has_array_params = False
        formatted_params = None
        if params:
            # Check if we have array parameters (keys ending with [])
            has_array_params = any(key.endswith("[]") for key in params.keys())
            if has_array_params:
                # Format array parameters manually
                formatted_params = self._format_array_params(params)
                # Build query string manually to preserve [] in key names (not URL-encoded)
                query_string = self._build_query_string(formatted_params)
                url = f"{base_url}?{query_string}" if query_string else base_url
                request_params = None
            else:
                url = base_url
                request_params = params
        else:
            url = base_url
            request_params = None
        
        def _make_request():
            """Helper to make the actual request with proper parameter formatting."""
            if has_array_params and formatted_params:
                query_string = self._build_query_string(formatted_params)
                request_url = f"{base_url}?{query_string}" if query_string else base_url
                return self._session.get(
                    request_url, headers=self._headers(use_jwt=use_jwt), params=None, timeout=self.timeout
                )
            else:
                return self._session.get(
                    url, headers=self._headers(use_jwt=use_jwt), params=request_params, timeout=self.timeout
                )
        
        try:
            response = _make_request()
        except requests.RequestException as exc:
            raise APIRequestError(f"Request to {url} failed: {self._redact(exc)}") from exc

        # Handle token expiration - try to refresh, then create new token, then retry
        if response.status_code == 401 and use_jwt and self.auto_refresh_jwt:
            # First try to refresh existing token
            if self._refresh_token:
                try:
                    self.refresh_jwt_token()
                    # Retry with refreshed token
                    response = _make_request()
                    if response.status_code != 401:
                        # Success, return the response
                        if not response.ok:
                            raise APIRequestError(
                                f"NovaPost API error {response.status_code}: {self._redact(response.text)}"
                            )
                        return response.json()
                except (JWTError, APIRequestError):
                    pass  # Refresh failed, try creating new token
            
            # If refresh failed or no refresh token, create new JWT token
            try:
                self.create_jwt_token()
                if self._jwt_token:
                    # Retry with new token
                    response = _make_request()
                    if response.status_code != 401:
                        # Success, return the response
                        if not response.ok:
                            raise APIRequestError(
                                f"NovaPost API error {response.status_code}: {self._redact(response.text)}"
                            )
                        return response.json()
            except (JWTError, APIRequestError):
                pass  # JWT creation failed, fall through to error handling

        if response.status_code in (401, 403):
            raise InvalidAPIKeyError(
                f"NovaPost API key invalid or unauthorized: {self._redact(response.text)}"
            )

        if not response.ok:
            raise APIRequestError(
                f"NovaPost API error {response.status_code}: {self._redact(response.text)}"
            )
        return response.json()
    
    def _post(self, path: str, data: Optional[Dict[str, Any]] = None, use_jwt: bool = True) -> Any:
        """
        Make a POST request to the API.
        
        Args:
            path: API endpoint path
            data: Optional request body data
            use_jwt: Whether to use JWT authentication (default: True)
        """
        url = f"{self.base_url}{path}"
        try:
            response = self._session.post(
                url, headers=self._headers(use_jwt=use_jwt), json=data, timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise APIRequestError(f"Request to {url} failed: {self._redact(exc)}") from exc

        # Handle token expiration - try to refresh, then create new token, then retry
        if response.status_code == 401 and use_jwt and self.auto_refresh_jwt:
            # First try to refresh existing token
            if self._refresh_token:
                try:
                    self.refresh_jwt_token()
                    # Retry with refreshed token
                    response = self._session.post(
                        url, headers=self._headers(use_jwt=use_jwt), json=data, timeout=self.timeout
                    )
                    if response.status_code != 401:
                        # Success, return the response
                        if not response.ok:
                            raise APIRequestError(
                                f"NovaPost API error {response.status_code}: {self._redact(response.text)}"
                            )
                        return response.json()
                except (JWTError, APIRequestError):
                    pass  # Refresh failed, try creating new token
            
            # If refresh failed or no refresh token, create new JWT token
            try:
                self.create_jwt_token()
                if self._jwt_token:
                    # Retry with new token
                    response = self._session.post(
                        url, headers=self._headers(use_jwt=use_jwt), json=data, timeout=self.timeout
                    )
                    if response.status_code != 401:
                        # Success, return the response
                        if not response.ok:
                            raise APIRequestError(
                                f"NovaPost API error {response.status_code}: {self._redact(response.text)}"
                            )
                        return response.json()
            except (JWTError, APIRequestError):
                pass  # JWT creation failed, fall through to error handling

        if response.status_code in (401, 403):
            raise InvalidAPIKeyError(
                f"NovaPost API key invalid or unauthorized: {self._redact(response.text)}"
            )

        if not response.ok:
            raise APIRequestError(
                f"NovaPost API error {response.status_code}: {self._redact(response.text)}"
            )
        return response.json()
    
    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """
        Convenience method to get data from an endpoint by name.
        
        Args:
            endpoint: Endpoint name (e.g., 'areas', 'cities', 'warehouses')
            params: Optional query parameters
        
        Returns:
            API response data
        """
        endpoint_path = self._get_endpoint(endpoint)
        return self._get(endpoint_path, params=params)

    def _get_endpoint(self, endpoint_name: str) -> str:
        """Get endpoint path by name. Falls back to simple path if not configured."""
        return self.endpoints.get(endpoint_name, f"/{endpoint_name.replace('_', '-')}")

    # ---- convenience methods used by Django integration -------------------------

    def list_divisions(
        self,
        country_codes: Optional[list] = None,
        division_categories: Optional[list] = None,
        name: Optional[str] = None,
        limit: Optional[int] = None,
        **kwargs
    ) -> Any:
        """
        Return list of divisions (branches/warehouses) with filtering options.
        
        Args:
            country_codes: List of country codes to filter by (e.g., ['PL', 'UA'])
            division_categories: List of division categories to filter by
            name: Name filter (supports wildcards like '*WROCŁAW*')
            limit: Maximum number of results to return (max 101, will be capped automatically)
            **kwargs: Additional query parameters
        
        Returns:
            List of divisions with all information (areas, cities, warehouses, etc.)
        """
        endpoint = self._get_endpoint("divisions")
        params = {}
        
        # Handle array parameters with [] notation for proper API formatting
        if country_codes:
            # Format as countryCodes[]=UA for array parameters
            params["countryCodes[]"] = country_codes if isinstance(country_codes, list) else [country_codes]
        if division_categories:
            params["divisionCategories[]"] = division_categories if isinstance(division_categories, list) else [division_categories]
        if name:
            params["name"] = name
        if limit:
            # API maximum limit is 101
            params["limit"] = min(int(limit), 101)
        
        # Handle page parameter if provided
        if "page" in kwargs:
            params["page"] = kwargs.pop("page")
        
        # Handle statuses as array parameter
        if "statuses" in kwargs:
            statuses = kwargs.pop("statuses")
            if statuses:
                params["statuses[]"] = statuses if isinstance(statuses, list) else [statuses]
        
        # Handle division_categories from kwargs if provided (in case it's passed differently)
        if "division_categories" in kwargs:
            div_cats = kwargs.pop("division_categories")
            if div_cats:
                params["divisionCategories[]"] = div_cats if isinstance(div_cats, list) else [div_cats]
        
        # Add any additional parameters
        params.update(kwargs)
        
        return self._get(endpoint, params=params)

    # Legacy methods for backward compatibility - now use divisions endpoint
    def list_areas(self) -> Any:
        """
        Return list of service areas (deprecated - uses divisions endpoint).
        
        Returns:
            List of areas
        """
        return self.list_divisions()

    def list_cities(self, area_ref: str = None, area_id: str = None) -> Any:
        """
        Return list of cities for the given area (deprecated - uses divisions endpoint).
        
        Args:
            area_ref: The area reference/ID to get cities for (preferred)
            area_id: The area/region ID to get cities for (legacy parameter)
        
        Returns:
            List of cities
        """
        area_param = area_ref or area_id
        if area_param:
            return self.list_divisions(name=f"*{area_param}*")
        return self.list_divisions()

    def list_warehouses(self, city_ref: str = None, city_id: str = None) -> Any:
        """
        Return list of warehouses for the given city (deprecated - uses divisions endpoint).
        
        Args:
            city_ref: The city reference/ID to get warehouses for (preferred)
            city_id: The city ID to get warehouses for (legacy parameter)
        
        Returns:
            List of warehouses
        """
        city_param = city_ref or city_id
        if city_param:
            return self.list_divisions(name=f"*{city_param}*")
        return self.list_divisions()

    def list_warehouse_types(self, warehouse_id: str = None, warehouse_ref: str = None) -> Any:
        """
        Return list of warehouse types for the given warehouse (deprecated - uses divisions endpoint).
        
        Args:
            warehouse_id: The warehouse ID to get types for (legacy parameter)
            warehouse_ref: The warehouse reference/ID to get types for (preferred)
        
        Returns:
            List of warehouse types
        """
        warehouse_param = warehouse_ref or warehouse_id
        if warehouse_param:
            return self.list_divisions(name=f"*{warehouse_param}*")
        return self.list_divisions()

