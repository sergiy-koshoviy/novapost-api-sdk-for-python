"""
Django management command to fetch and cache UA divisions.

This command fetches all divisions for Ukraine (UA) from NovaPost API
and saves them to a JSON file for fast client-side searching.

Usage:
    python manage.py cache_ua_divisions

Run it from your scheduler (cron, Celery beat) or create the Django-Q schedule once with
``novapost.tasks.setup_novapost_schedules()``. It stores the list in the Django cache
(``NOVAPOST_UA_DIVISIONS_CACHE_KEY``) and in the JSON file ``NOVAPOST_UA_DIVISIONS_FILE``, which
the ``cached_ua_divisions`` view reads when the cache is empty.
"""

import json
import os
import time
from django.core.management.base import BaseCommand
from django.core.cache import cache

from novapost import conf
from novapost.client import NovaPostClient, NovaPostError


class Command(BaseCommand):
    help = 'Fetch and cache all UA divisions from NovaPost API'

    def add_arguments(self, parser):
        """
        Kept for backward compatibility. Output file is no longer used by default,
        as data is stored in Redis cache via Django's cache framework.
        """
        parser.add_argument(
            "--output-file",
            type=str,
            default=None,
            help=(
                "Deprecated and ignored: the file is NOVAPOST_UA_DIVISIONS_FILE."
            ),
        )

    def handle(self, *args, **options):
        cache_key = conf.ua_divisions_cache_key()
        self.stdout.write(
            f"Fetching UA divisions and storing to cache key: {cache_key}"
        )
        
        try:
            # Initialize client (reads config from environment/settings)
            client = NovaPostClient.from_env(mode=conf.mode())
            
            # Fetch all divisions page by page
            all_divisions = []
            page = 1
            has_more = True
            # Small delay between page requests to avoid hitting NovaPost rate limits.
            # Can be tuned via NOVAPOST_PAGE_DELAY_SECONDS env var (default: 0.5s).
            try:
                page_delay = float(os.getenv("NOVAPOST_PAGE_DELAY_SECONDS", "0.5"))
            except (TypeError, ValueError):
                page_delay = 0.5
            
            while has_more:
                self.stdout.write(f'Fetching page {page}...', ending='')
                
                try:
                    # Fetch with limit=101 (API maximum)
                    # Note: prohibitedIssuance parameter seems to filter out all results, so we only use statuses
                    result = client.list_divisions(
                        country_codes=['UA'],
                        statuses=['Working'],
                        limit=101,  # API maximum
                        page=page,
                    )
                    
                    # Handle different response formats
                    divisions = []
                    if isinstance(result, list):
                        divisions = result
                        has_more = len(divisions) >= 101  # If we got full page, there might be more
                    elif isinstance(result, dict):
                        if 'items' in result:
                            divisions = result['items']
                            last_page = result.get('last_page', page)
                            has_more = page < last_page
                        elif 'results' in result:
                            divisions = result['results']
                            has_more = len(divisions) >= 101
                        elif 'data' in result:
                            divisions = result['data']
                            has_more = len(divisions) >= 101
                        else:
                            # Try to extract divisions from response
                            divisions = result.get('divisions', [])
                            has_more = False
                    
                    if not divisions:
                        self.stdout.write(self.style.WARNING(' No divisions found in response'))
                        has_more = False
                        break
                    
                    all_divisions.extend(divisions)
                    self.stdout.write(self.style.SUCCESS(f' ✓ Got {len(divisions)} divisions (total: {len(all_divisions)})'))
                    
                    page += 1
                    
                    # Safety limit to prevent infinite loops
                    if page > 10000:
                        self.stdout.write(self.style.WARNING('Reached safety limit of 10000 pages'))
                        break

                    # Be gentle with NovaPost API – wait a bit between page requests
                    if has_more and page_delay > 0:
                        time.sleep(page_delay)
                        
                except NovaPostError as e:
                    self.stdout.write(self.style.ERROR(f' Error: {e}'))
                    break
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f' Unexpected error: {e}'))
                    break
            
            # Validate that we have divisions before saving
            if not all_divisions:
                error_msg = (
                    "No divisions were fetched. The cache will not be updated."
                )
                self.stdout.write(self.style.ERROR(f"\n✗ {error_msg}"))
                self.stdout.write(self.style.WARNING("This could indicate:"))
                self.stdout.write(
                    self.style.WARNING("  - API authentication issue")
                )
                self.stdout.write(
                    self.style.WARNING("  - API returned no results")
                )
                self.stdout.write(
                    self.style.WARNING("  - Network connectivity problem")
                )

                # Do not overwrite existing cache with empty data
                existing = cache.get(cache_key)
                if existing:
                    self.stdout.write(
                        self.style.WARNING(
                            "\nExisting cache entry found. Keeping existing cache."
                        )
                    )
                else:
                    self.stdout.write(
                        self.style.WARNING(
                            "\nNo existing cache entry found. Cache will not be created."
                        )
                    )

                raise ValueError(error_msg)

            # Save to cache (only if we have data)
            self.stdout.write(
                f"\nSaving {len(all_divisions)} divisions to cache key '{cache_key}'..."
            )
            try:
                # Store raw list in cache; serialization is handled by cache backend
                cache.set(cache_key, all_divisions, timeout=conf.ua_divisions_cache_timeout())
                self.stdout.write(
                    self.style.SUCCESS(
                        f"\n✓ Successfully cached {len(all_divisions)} UA divisions "
                        f"to the cache (key='{cache_key}')"
                    )
                )
                self._write_file(all_divisions)
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(
                        f"Failed to store UA divisions in cache key '{cache_key}': {e}"
                    )
                )
                raise
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"\n✗ Error: {e}"))
            raise

    def _write_file(self, divisions) -> None:
        """Keep the JSON file beside the cache; written to a temporary name first, so a reader
        never sees half a file."""
        path = conf.ua_divisions_file()
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(divisions, handle, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError as exc:
            self.stdout.write(self.style.WARNING(f"Could not write {path}: {exc}"))

