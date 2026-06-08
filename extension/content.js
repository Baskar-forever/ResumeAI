function extractJobDescription() {
    // STRATEGY 1: The "About the job" text-search method (Bulletproof for LinkedIn)
    // Find all h2 and h3 tags on the page
    const headings = Array.from(document.querySelectorAll('h2, h3, h1'));
    
    // Look for the one that says "About the job"
    const aboutJobHeading = headings.find(h => 
        h.innerText.trim().toLowerCase().includes('about the job') ||
        h.innerText.trim().toLowerCase().includes('job description')
    );
    
    if (aboutJobHeading) {
        // Grab the container holding this heading
        let container = aboutJobHeading.parentElement;
        
        // Keep moving up the HTML tree until we find the box holding the full text
        while (container && container.innerText.length < 200 && container.parentElement) {
            container = container.parentElement;
        }
        
        if (container && container.innerText.length > 200) {
            // Clean up the text (remove "About the job" so it doesn't waste tokens)
            let finalOutput = container.innerText.trim();
            return finalOutput;
        }
    }

    // STRATEGY 2: Fallback Selectors (For Indeed, Glassdoor, etc.)
    const selectors = [
        '#jobDescriptionText', // Standard Indeed ID
        '.jobs-description-content__text', // Standard LinkedIn
        '.show-more-less-html__markup', // LinkedIn alternative wrapper
        '[id*="job-details"]', // Fuzzy Match: ID containing "job-details"
        '[class*="job-description"]' // Fuzzy Match: Class containing "job-description"
    ];

    for (let selector of selectors) {
        const element = document.querySelector(selector);
        // Ensure we actually grab a chunk of text
        if (element && element.innerText && element.innerText.length > 200) {
            return element.innerText.trim();
        }
    }
    
    return "";
}

// Pass the result back to the popup
extractJobDescription();    