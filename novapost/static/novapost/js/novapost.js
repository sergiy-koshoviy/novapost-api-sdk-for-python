document.addEventListener("DOMContentLoaded", function () {
  const deliveryRadios = document.querySelectorAll('input[name="delivery_method"]');
  const novapostSection = document.getElementById("novapost-section");
  const countrySelect = document.getElementById("novapost-country");
  const divisionCategorySelect = document.getElementById("novapost-division-category");
  const divisionSearchInput = document.getElementById("novapost-division-search");
  const divisionHiddenInput = document.getElementById("novapost-division");
  const divisionResults = document.getElementById("novapost-division-results");

  const base = "/novapost";
  let allDivisions = [];
  let filteredDivisions = [];
  let searchTimeout = null;
  let isFetching = false;
  let currentPage = 1;
  let hasMorePages = true;
  let selectedIndex = -1;
  let currentCountry = "";
  let stopFetching = false;
  let currentFetchSearchTerm = ""; // Track search term used for current fetch
  let abortController = null; // AbortController to cancel ongoing fetch requests

  // Toggle NovaPost section
  function toggleNovaPostSection() {
    const selected = document.querySelector('input[name="delivery_method"]:checked');
    if (!selected) return;
    
    if (selected.value === "novapost") {
      novapostSection.classList.remove("hidden");
      const addressGroup = document.getElementById("address-group");
      if (addressGroup) {
        addressGroup.style.display = "none";
        const addressInput = addressGroup.querySelector("input, textarea");
        if (addressInput) addressInput.removeAttribute("required");
      }
    } else {
      novapostSection.classList.add("hidden");
      hideResults();
      const addressGroup = document.getElementById("address-group");
      if (addressGroup) {
        addressGroup.style.display = "block";
        const addressInput = addressGroup.querySelector("input, textarea");
        if (addressInput) addressInput.setAttribute("required", "required");
      }
    }
  }

  function hideResults() {
    if (divisionResults) divisionResults.classList.add("hidden");
    selectedIndex = -1;
  }

  function showResults() {
    if (divisionResults && filteredDivisions.length > 0) {
      divisionResults.classList.remove("hidden");
    }
  }

  // Filter divisions by search term
  function filterDivisions(searchTerm) {
    if (!searchTerm || searchTerm.length < 3) {
      filteredDivisions = [];
      return;
    }
    
    // Split search term into tokens (words/numbers), removing empty strings
    const tokens = searchTerm.toLowerCase().trim().split(/\s+/).filter(token => token.length > 0);
    
    if (tokens.length === 0) {
      filteredDivisions = [];
      return;
    }
    
    // Combine all searchable fields into one searchable text
    filteredDivisions = allDivisions.filter(item => {
      const name = (item.name || item.title || "").toLowerCase();
      const address = (item.address || "").toLowerCase();
      const displayAddress = (item.displayAddress || "").toLowerCase();
      const settlement = (item.fullAddress?.settlement || "").toLowerCase();
      const street = (item.fullAddress?.street || "").toLowerCase();
      const building = (item.fullAddress?.building || "").toLowerCase();
      
      // Combine all fields into one searchable text
      const searchableText = [
        name,
        address,
        displayAddress,
        settlement,
        street,
        building
      ].filter(Boolean).join(" ");
      
      // First check for exact match (case-insensitive)
      if (searchableText === searchTerm.toLowerCase()) {
        return true;
      }
      
      // Then check if all tokens appear in the searchable text (order-independent)
      // This allows matching "* львів * 30342 *" or "* 30342 * львів *"
      const allTokensMatch = tokens.every(token => searchableText.includes(token));
      
      return allTokensMatch;
    });
    
    console.log(`Filtered ${filteredDivisions.length} divisions from ${allDivisions.length} total for search: "${searchTerm}"`);
  }

  // Render results dropdown
  function renderResults() {
    if (!divisionResults) return;
    divisionResults.innerHTML = "";

    if (isFetching && filteredDivisions.length === 0) {
      const loading = document.createElement("div");
      loading.className = "novapost-search-loading";
      loading.textContent = "Loading...";
      divisionResults.appendChild(loading);
      showResults();
      return;
    }

    if (filteredDivisions.length === 0 && divisionSearchInput && divisionSearchInput.value.trim().length >= 3) {
      const noResults = document.createElement("div");
      noResults.className = "novapost-search-loading";
      noResults.textContent = `No divisions found for "${divisionSearchInput.value.trim()}"`;
      divisionResults.appendChild(noResults);
      divisionResults.classList.remove("hidden");
      return;
    }

    // Limit displayed results to top 20 for performance
    const maxDisplayResults = 20;
    const displayDivisions = filteredDivisions.slice(0, maxDisplayResults);
    
    displayDivisions.forEach((item, index) => {
      const div = document.createElement("div");
      div.className = "novapost-search-result-item";
      if (index === selectedIndex) div.classList.add("selected");
      
      // Store item data in dataset for event delegation
      div.dataset.itemIndex = index;

      const label = document.createElement("div");
      label.className = "result-label";
      const name = item.name || item.title || "";
      const displayAddress = item.displayAddress || 
                            (item.fullAddress ? 
                              [item.fullAddress.settlement, item.fullAddress.street, item.fullAddress.building]
                                .filter(Boolean).join(", ") : 
                            "") ||
                            item.address || "";
      label.textContent = displayAddress ? `${name} - ${displayAddress}` : name;

      const loc = document.createElement("div");
      loc.className = "result-location";
      loc.textContent = displayAddress;

      div.appendChild(label);
      if (displayAddress) div.appendChild(loc);

      // Use immediate click handler with proper event handling
      div.addEventListener("click", (e) => {
        e.stopPropagation();
        e.preventDefault();
        // Immediately stop fetching and select
        selectDivision(item);
        return false;
      });
      
      // Use mousedown to stop fetching immediately on interaction
      div.addEventListener("mousedown", (e) => {
        e.stopPropagation();
        // Stop all fetching and searching immediately
        stopFetching = true;
        isFetching = false;
        hasMorePages = false;
        
        // Abort any ongoing fetch requests
        if (abortController) {
          abortController.abort();
          abortController = null;
        }
        
        if (searchTimeout) {
          clearTimeout(searchTimeout);
          searchTimeout = null;
        }
        currentFetchSearchTerm = "";
      });
      
      div.addEventListener("mouseenter", () => {
        selectedIndex = index;
        // Update selection without full re-render during fetch
        const items = divisionResults.querySelectorAll(".novapost-search-result-item");
        items.forEach((el, i) => {
          if (i === index) {
            el.classList.add("selected");
          } else {
            el.classList.remove("selected");
          }
        });
      });

      divisionResults.appendChild(div);
    });

    // Show message if there are more results than displayed
    if (filteredDivisions.length > maxDisplayResults) {
      const moreResults = document.createElement("div");
      moreResults.className = "novapost-search-loading";
      moreResults.textContent = `Showing ${maxDisplayResults} of ${filteredDivisions.length} results. Refine your search to see more.`;
      divisionResults.appendChild(moreResults);
    }
    
    // Only show "Load more" if we have less than 10 results and more pages available
    if (hasMorePages && !isFetching && filteredDivisions.length > 0 && filteredDivisions.length < 10) {
      const loadMore = document.createElement("div");
      loadMore.className = "novapost-search-load-more";
      loadMore.textContent = "Load more...";
      loadMore.addEventListener("click", () => {
        stopFetching = false; // Reset stop flag to allow more fetching
        fetchDivisions(true);
      });
      divisionResults.appendChild(loadMore);
    }

    showResults();
  }

  function selectDivision(item) {
    if (!divisionSearchInput || !divisionHiddenInput) return;
    
    // Stop all fetching and searching immediately when option is selected
    stopFetching = true;
    isFetching = false;
    hasMorePages = false; // Stop pagination
    
    // Abort any ongoing fetch requests
    if (abortController) {
      abortController.abort();
      abortController = null;
    }
    
    // Clear any pending search timeouts
    if (searchTimeout) {
      clearTimeout(searchTimeout);
      searchTimeout = null;
    }
    
    // Reset fetch search term to prevent any new fetches
    currentFetchSearchTerm = "";
    
    const name = item.name || item.title || "";
    const displayAddress = item.displayAddress || 
                          (item.fullAddress ? 
                            [item.fullAddress.settlement, item.fullAddress.street, item.fullAddress.building]
                              .filter(Boolean).join(", ") : 
                            "") ||
                          item.address || "";
    divisionSearchInput.value = displayAddress ? `${name} - ${displayAddress}` : name;
    
    // Store division ID in hidden input
    const divisionId = item.id || item.ref || item.code || "";
    divisionHiddenInput.value = divisionId;
    
    // Extract settlement ID from various possible locations in API response
    // The API returns settlement as an object with id property: { settlement: { id: 125034, ... } }
    const settlementId = item.settlement?.id ||
                        item.settlementId || 
                        item.settlement_id || 
                        item.settlementRef ||
                        item.settlement_ref ||
                        item.fullAddress?.settlement?.id ||
                        item.fullAddress?.settlementId ||
                        item.fullAddress?.settlement_id ||
                        item.fullAddress?.settlementRef ||
                        item.fullAddress?.settlement_ref ||
                        "";
    
    // Store additional data as data attributes for easy access
    divisionHiddenInput.setAttribute('data-division-id', divisionId);
    divisionHiddenInput.setAttribute('data-settlement-id', settlementId);
    divisionHiddenInput.setAttribute('data-division-name', name);
    divisionHiddenInput.setAttribute('data-display-address', displayAddress);
    
    hideResults();
  }

  // Load cached UA divisions from server
  async function loadCachedUADivisions() {
    try {
      const response = await fetch(`${base}/cached-ua-divisions/`);
      if (!response.ok) {
        console.warn("Failed to load cached UA divisions, falling back to API");
        return null;
      }
      const data = await response.json();
      return Array.isArray(data) ? data : [];
    } catch (err) {
      console.warn("Error loading cached UA divisions, falling back to API:", err);
      return null;
    }
  }

  // Fetch all divisions page by page and filter as we go
  async function fetchDivisions(append = false) {
    if (isFetching) return;

    const countryCode = countrySelect ? countrySelect.value : "";
    const divisionCategory = divisionCategorySelect ? divisionCategorySelect.value : "";
    const searchTerm = divisionSearchInput ? divisionSearchInput.value.trim() : "";
    
    // Don't fetch if division category is not selected
    if (!divisionCategory) {
      console.log("Division category not selected, skipping fetch");
      return;
    }
    
    // For UA country, use cached file instead of API requests
    if (countryCode === "UA" && !append) {
      isFetching = true;
      renderResults();
      
      try {
        console.log("[DEBUG] Loading cached UA divisions...");
        const cachedDivisions = await loadCachedUADivisions();
        
        if (cachedDivisions && cachedDivisions.length > 0) {
          // Filter by division category
          allDivisions = cachedDivisions.filter(div => {
            const divCategory = div.category || div.divisionCategory || div.type;
            return divCategory === divisionCategory;
          });
          
          console.log(`[DEBUG] Loaded ${allDivisions.length} UA divisions from cache (filtered by category: ${divisionCategory})`);
          
          // Filter by search term if provided
          if (searchTerm.length >= 3) {
            filterDivisions(searchTerm);
          } else {
            filteredDivisions = [];
          }
          
          isFetching = false;
          hasMorePages = false; // No pagination for cached data
          renderResults();
          return;
        } else {
          // Fall back to API if cache is not available
          console.log("[DEBUG] Cached UA divisions not available, falling back to API");
        }
      } catch (err) {
        console.error("Error loading cached UA divisions:", err);
        // Fall back to API
      }
    }
    
    // For non-UA countries or if cache failed, use API
    // Abort any previous fetch requests
    if (abortController) {
      abortController.abort();
    }
    
    // Create new AbortController for this fetch operation
    abortController = new AbortController();
    const signal = abortController.signal;
    
    // Store the search term for this fetch operation
    currentFetchSearchTerm = searchTerm;
    
    if (countryCode !== currentCountry) {
      allDivisions = [];
      currentPage = 1;
      hasMorePages = true;
      currentCountry = countryCode;
      stopFetching = false;
    }

    if (!append) {
      allDivisions = [];
      currentPage = 1;
      hasMorePages = true;
      filteredDivisions = [];
      stopFetching = false;
    }

    isFetching = true;
    renderResults();

    try {
      let lastPage = null;
      
      while (hasMorePages && !stopFetching && !signal.aborted) {
        // Check if search term changed during fetch - if so, break and restart
        const currentInputValue = divisionSearchInput ? divisionSearchInput.value.trim() : "";
        if (currentInputValue !== currentFetchSearchTerm) {
          console.log("Search term changed during fetch, stopping current request");
          stopFetching = true;
          break;
        }

        const divisionCategory = divisionCategorySelect ? divisionCategorySelect.value : "";
        
        const params = new URLSearchParams({
          limit: "1000",
          page: currentPage.toString(),
          prohibitedIssuance: "false",
        });
        if (countryCode) params.append("countryCodes[]", countryCode);
        if (divisionCategory) params.append("divisionCategories[]", divisionCategory);
        params.append("statuses[]", "Working");

        const response = await fetch(`${base}/divisions/?${params.toString()}`, { signal });
        if (!response.ok) throw new Error("Failed to fetch divisions");

        const data = await response.json();
        
        // Parse paginated response: {items: [...], current_page: 1, last_page: 1035, ...}
        let divisions = [];
        if (Array.isArray(data)) {
          divisions = data;
        } else if (data.items && Array.isArray(data.items)) {
          divisions = data.items;
          lastPage = data.last_page || null;
          hasMorePages = currentPage < (data.last_page || 1);
        } else if (data.results && Array.isArray(data.results)) {
          divisions = data.results;
        } else if (data.data && Array.isArray(data.data)) {
          divisions = data.data;
        }

        if (divisions.length === 0) {
          hasMorePages = false;
          break;
        }

        allDivisions = [...allDivisions, ...divisions];

        // Filter immediately if search term exists
        if (searchTerm.length >= 3) {
          filterDivisions(searchTerm);
          // Only render if not currently processing a click/interaction
          // Use requestAnimationFrame to avoid blocking clicks
          requestAnimationFrame(() => {
            if (!stopFetching || filteredDivisions.length < 10) {
              renderResults();
            }
          });
          
          // Stop if we found 10 or more matches
          if (filteredDivisions.length >= 10) {
            stopFetching = true;
            // Don't set hasMorePages = false, keep it true so we can resume later
            break;
          }
        }

        // Check pagination
        if (lastPage !== null) {
          hasMorePages = currentPage < lastPage;
        } else {
          hasMorePages = divisions.length >= 1000;
        }
        
        currentPage++;
      }

      // Only do final filter if search term hasn't changed
      const finalInputValue = divisionSearchInput ? divisionSearchInput.value.trim() : "";
      if (finalInputValue === currentFetchSearchTerm && searchTerm.length >= 3) {
        filterDivisions(searchTerm);
      }

      isFetching = false;
      abortController = null;
      
      // If search term changed, start new fetch with new term
      if (finalInputValue !== currentFetchSearchTerm && finalInputValue.length >= 3) {
        console.log("Starting new fetch with updated search term");
        fetchDivisions(false);
      } else {
        renderResults();
      }
    } catch (err) {
      // Ignore abort errors (they're expected when user selects an option)
      if (err.name === 'AbortError') {
        console.log("Fetch aborted (user selected option)");
        isFetching = false;
        abortController = null;
        return;
      }
      console.error("Error fetching divisions:", err);
      isFetching = false;
      abortController = null;
      renderResults();
    }
  }

  // Handle search input
  function handleSearchInput(event) {
    // Check if division category is selected
    const divisionCategory = divisionCategorySelect ? divisionCategorySelect.value : "";
    if (!divisionCategory) {
      event.target.value = "";
      event.target.placeholder = "Please select a division category first";
      return;
    }
    
    const searchTerm = event.target.value.trim();
    selectedIndex = -1;

    if (searchTerm.length < 3) {
      filteredDivisions = [];
      hideResults();
      if (divisionHiddenInput) divisionHiddenInput.value = "";
      stopFetching = false; // Reset stop flag
      currentFetchSearchTerm = ""; // Reset fetch search term
      return;
    }

    // If search term changed, immediately clear old results and reset
    if (searchTerm !== currentFetchSearchTerm) {
      // Clear old filtered results immediately
      filteredDivisions = [];
      if (divisionResults) {
        divisionResults.innerHTML = "";
      }
      
      // Stop current fetch if running
      if (isFetching) {
        console.log("Search term changed, stopping current fetch");
        stopFetching = true;
        if (abortController) {
          abortController.abort();
          abortController = null;
        }
        isFetching = false;
      }
      
      // Reset for new search
      allDivisions = [];
      currentPage = 1;
      hasMorePages = true;
      stopFetching = false;
      currentFetchSearchTerm = searchTerm;
    }

    // Debounce filtering
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(() => {
      // Double-check search term hasn't changed during debounce
      const currentSearchTerm = divisionSearchInput ? divisionSearchInput.value.trim() : "";
      if (currentSearchTerm !== searchTerm) {
        return; // Search term changed, skip this debounced execution
      }

      // Filter existing cached divisions first
      filterDivisions(currentSearchTerm);
      renderResults();

      // If no results found and we have more pages, start fetching
      if (filteredDivisions.length === 0 && hasMorePages && !isFetching) {
        fetchDivisions(false);
      }
      // If we have results but less than 10, continue fetching
      else if (filteredDivisions.length > 0 && filteredDivisions.length < 10 && hasMorePages && !isFetching && !stopFetching) {
        fetchDivisions(true);
      }
      // If no divisions cached at all, start fetching
      else if (allDivisions.length === 0 && !isFetching) {
        stopFetching = false; // Reset stop flag
        fetchDivisions(false).then(() => {
          filterDivisions(searchTerm);
          renderResults();
        });
      }
    }, 300);
  }

  // Handle keyboard navigation
  function handleKeyDown(event) {
    if (!divisionResults || divisionResults.classList.contains("hidden")) return;

    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        if (selectedIndex < filteredDivisions.length - 1) {
          selectedIndex++;
          renderResults();
        }
        break;
      case "ArrowUp":
        event.preventDefault();
        if (selectedIndex > 0) {
          selectedIndex--;
          renderResults();
        }
        break;
      case "Enter":
        event.preventDefault();
        if (selectedIndex >= 0 && selectedIndex < filteredDivisions.length) {
          selectDivision(filteredDivisions[selectedIndex]);
        }
        break;
      case "Escape":
        hideResults();
        break;
    }
  }

  // Handle country change
  function handleCountryChange() {
    const searchTerm = divisionSearchInput ? divisionSearchInput.value.trim() : "";
    if (divisionSearchInput) divisionSearchInput.value = "";
    if (divisionHiddenInput) divisionHiddenInput.value = "";
    allDivisions = [];
    filteredDivisions = [];
    currentPage = 1;
    hasMorePages = true;
    currentCountry = countrySelect ? countrySelect.value : "";
    stopFetching = false; // Reset stop flag
    hideResults();

    // Check if division category is selected before fetching
    const divisionCategory = divisionCategorySelect ? divisionCategorySelect.value : "";
    if (!divisionCategory) {
      return; // Don't fetch if category is not selected
    }

    if (searchTerm.length >= 3) {
      if (divisionSearchInput) divisionSearchInput.value = searchTerm;
      fetchDivisions(false).then(() => {
        filterDivisions(searchTerm);
        renderResults();
      });
    }
  }

  // Handle division category change
  function handleDivisionCategoryChange() {
    const divisionCategory = divisionCategorySelect ? divisionCategorySelect.value : "";
    
    // Enable/disable search input based on category selection
    if (divisionSearchInput) {
      if (divisionCategory) {
        divisionSearchInput.disabled = false;
        divisionSearchInput.placeholder = "Type at least 3 characters to search...";
      } else {
        divisionSearchInput.disabled = true;
        divisionSearchInput.placeholder = "Please select a division category first";
        divisionSearchInput.value = "";
      }
    }
    
    // Reset search when category changes
    if (divisionHiddenInput) divisionHiddenInput.value = "";
    allDivisions = [];
    filteredDivisions = [];
    currentPage = 1;
    hasMorePages = true;
    stopFetching = false;
    hideResults();
    
    // If there's a search term and category is selected, fetch divisions
    const searchTerm = divisionSearchInput ? divisionSearchInput.value.trim() : "";
    if (divisionCategory && searchTerm.length >= 3) {
      fetchDivisions(false).then(() => {
        filterDivisions(searchTerm);
        renderResults();
      });
    }
  }

  // Event listeners
  deliveryRadios.forEach(radio => radio.addEventListener("change", toggleNovaPostSection));
  if (countrySelect) countrySelect.addEventListener("change", handleCountryChange);
  if (divisionCategorySelect) divisionCategorySelect.addEventListener("change", handleDivisionCategoryChange);
  if (divisionSearchInput) {
    divisionSearchInput.addEventListener("input", handleSearchInput);
    divisionSearchInput.addEventListener("keydown", handleKeyDown);
    divisionSearchInput.addEventListener("focus", () => {
      if (filteredDivisions.length > 0) showResults();
    });
  }
  
  // Initialize: disable search input if no category is selected
  if (divisionCategorySelect && divisionSearchInput) {
    const divisionCategory = divisionCategorySelect.value;
    if (!divisionCategory) {
      divisionSearchInput.disabled = true;
      divisionSearchInput.placeholder = "Please select a division category first";
    }
  }
  document.addEventListener("click", (event) => {
    if (divisionSearchInput && divisionResults &&
        !divisionSearchInput.contains(event.target) &&
        !divisionResults.contains(event.target)) {
      hideResults();
    }
  });

  toggleNovaPostSection();
});

// Global helper functions for form submission
// These functions are available outside the DOMContentLoaded scope

/**
 * Get NovaPost address data from the form.
 * @returns {Object|null} Object with name, settlement_id, division_id, or null if not selected
 */
function getNovaPostAddressData() {
  const deliveryMethod = document.querySelector('input[name="delivery_method"]:checked');
  if (!deliveryMethod || deliveryMethod.value !== 'novapost') {
    return null;
  }
  
  const divisionHiddenInput = document.getElementById('novapost-division');
  if (!divisionHiddenInput || !divisionHiddenInput.value) {
    return null;
  }
  
  const divisionId = divisionHiddenInput.getAttribute('data-division-id') || divisionHiddenInput.value;
  const settlementId = divisionHiddenInput.getAttribute('data-settlement-id');
  const divisionName = divisionHiddenInput.getAttribute('data-division-name') || '';
  const displayAddress = divisionHiddenInput.getAttribute('data-display-address') || '';
  
  // Build full name from division name and address
  const fullName = displayAddress ? `${divisionName} - ${displayAddress}` : divisionName;
  
  if (!divisionId) {
    console.warn('NovaPost: Division ID is missing');
    return null;
  }
  
  if (!settlementId) {
    console.warn('NovaPost: Settlement ID is missing. The division may not have been properly selected.');
    // Try to extract from the division item if available in the filteredDivisions array
    // This is a fallback in case the data attribute wasn't set properly
    return null;
  }
  
  const parsedSettlementId = parseInt(settlementId, 10);
  const parsedDivisionId = parseInt(divisionId, 10);
  
  if (isNaN(parsedSettlementId) || isNaN(parsedDivisionId)) {
    console.warn('NovaPost: Invalid settlement_id or division_id values');
    return null;
  }
  
  return {
    name: fullName,
    settlement_id: parsedSettlementId,
    division_id: parsedDivisionId,
  };
}

/**
 * Build complete order form data including NovaPost address if selected.
 * @param {Object} baseFormData - Base form data object
 * @returns {Object} Complete form data with nested structure
 * @throws {Error} If validation fails
 */
function buildOrderFormData(baseFormData = {}) {
  const deliveryMethod = document.querySelector('input[name="delivery_method"]:checked');
  const isNovaPost = deliveryMethod && deliveryMethod.value === 'novapost';
  
  // Validate delivery method
  if (!deliveryMethod) {
    throw new Error('Delivery method is required');
  }
  
  // Validate address based on delivery method
  if (deliveryMethod.value === 'pickup') {
    const addressInput = document.querySelector('#address-group input, #address-group textarea');
    if (!addressInput || !addressInput.value.trim()) {
      throw new Error('Address is required for pickup delivery');
    }
  }
  
  // Validate NovaPost data if NovaPost is selected
  if (isNovaPost) {
    const divisionCategory = document.getElementById('novapost-division-category');
    const divisionHiddenInput = document.getElementById('novapost-division');
    
    if (!divisionCategory || !divisionCategory.value) {
      throw new Error('Division category is required for NovaPost delivery');
    }
    
    if (!divisionHiddenInput || !divisionHiddenInput.value) {
      throw new Error('Please select a NovaPost division');
    }
    
    const novapostData = getNovaPostAddressData();
    if (!novapostData) {
      throw new Error('NovaPost division selection is invalid');
    }
    
    // Build nested structure
    return {
      ...baseFormData,
      order: {
        ...(baseFormData.order || {}),
        order_novapost_address: {
          name: novapostData.name,
          settlement_id: novapostData.settlement_id,
          division_id: novapostData.division_id,
        }
      }
    };
  }
  
  // For pickup delivery, return base form data
  return baseFormData;
}
