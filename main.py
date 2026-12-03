import argparse
import asyncio
import contextlib
import datetime
import os
import sys
from dataclasses import asdict, dataclass, field

import pandas as pd
from playwright.async_api import (
    Error as PlaywrightError,
)
from playwright.async_api import (
    TimeoutError as PlaywrightTimeoutError,
)
from playwright.async_api import (
    async_playwright,
)


@dataclass
class Business:
    """holds business data"""
    name: str = None
    address: str = None
    domain: str = None
    website: str = None
    phone_number: str = None
    category: str = None
    location: str = None
    reviews_count: int = None
    reviews_average: float = None
    latitude: float = None
    longitude: float = None
    
    def __hash__(self):
        """Make Business hashable for duplicate detection.
        Consider businesses different if:
        - Name is different, OR
        - Same name but different non-empty contact info (domain/website/phone)
        """
        hash_fields = [self.name]
        if self.domain:
            hash_fields.append(f"domain:{self.domain}")
        if self.website:
            hash_fields.append(f"website:{self.website}")
        if self.phone_number:
            hash_fields.append(f"phone:{self.phone_number}")
        
        return hash(tuple(hash_fields))

@dataclass
class BusinessList:
    """holds list of Business objects,
    and save to both excel and csv
    """
    business_list: list[Business] = field(default_factory=list)
    _seen_businesses: set = field(default_factory=set, init=False)
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    save_at = os.path.join('GMaps Data', today)
    os.makedirs(save_at, exist_ok=True)

    def add_business(self, business: Business):
        """Add a business to the list if it's not a duplicate based on key attributes"""
        business_hash = hash(business)
        if business_hash not in self._seen_businesses:
            self.business_list.append(business)
            self._seen_businesses.add(business_hash)
    
    def dataframe(self):
        """transform business_list to pandas dataframe

        Returns: pandas dataframe
        """
        return pd.json_normalize(
            (asdict(business) for business in self.business_list), sep="_"
        )

    def save_to_excel(self, filename):
        """saves pandas dataframe to excel (xlsx) file

        Args:
            filename (str): filename
        """
        self.dataframe().to_excel(f"{self.save_at}/{filename}.xlsx", index=False)

    def save_to_csv(self, filename):
        """saves pandas dataframe to csv file

        Args:
            filename (str): filename
        """
        self.dataframe().to_csv(f"{self.save_at}/{filename}.csv", index=False)

def extract_coordinates_from_url(url: str) -> tuple[float, float]:
    """helper function to extract coordinates from url"""
    try:
        coordinates = url.split('/@')[-1].split('/')[0]
        # return latitude, longitude
        return float(coordinates.split(',')[0]), float(coordinates.split(',')[1])
    except (ValueError, IndexError, AttributeError):
        return None, None

async def scrape_listing_details(context, url: str, search_query: str, sem: asyncio.Semaphore, progress_info: dict) -> Business:
    """Worker task that navigates to a business listing URL and extracts details"""
    async with sem:
        page = await context.new_page()
        try:
            # Set high timeout for loading maps pages
            await page.goto(url, timeout=45000)
            
            name_attribute = 'h1.DUwDvf'
            # Wait for either the main header or a short duration
            try:
                await page.wait_for_selector(name_attribute, timeout=15000)
            except PlaywrightTimeoutError:
                print(f"Timed out waiting for business header on {url[:45]}...")
            
            business = Business()
            
            # 1. Name
            if await page.locator(name_attribute).count() > 0:
                name_value = await page.locator(name_attribute).inner_text()
                business.name = name_value.strip()
            else:
                business.name = ""
                
            # If we failed to get a name, this page didn't load properly
            if not business.name:
                progress_info["completed"] += 1
                print(f"[{progress_info['completed']}/{progress_info['total']}] Failed to load name details for {url:.45s}...")
                return None

            # 2. Address
            address_xpath = '//button[@data-item-id="address"]//div[contains(@class, "fontBodyMedium")]'
            if await page.locator(address_xpath).count() > 0:
                business.address = (await page.locator(address_xpath).first.inner_text()).strip()
            else:
                business.address = ""

            # 3. Website & Domain
            website_xpath = '//a[@data-item-id="authority"]//div[contains(@class, "fontBodyMedium")]'
            if await page.locator(website_xpath).count() > 0:
                web_text = (await page.locator(website_xpath).first.inner_text()).strip()
                business.domain = web_text
                if not web_text.startswith("http"):
                    business.website = f"https://{web_text}"
                else:
                    business.website = web_text
            else:
                business.domain = ""
                business.website = ""

            # 4. Phone Number
            phone_number_xpath = '//button[contains(@data-item-id, "phone:tel:")]//div[contains(@class, "fontBodyMedium")]'
            if await page.locator(phone_number_xpath).count() > 0:
                business.phone_number = (await page.locator(phone_number_xpath).first.inner_text()).strip()
            else:
                business.phone_number = ""

            # 5. Reviews Count
            review_count_xpath = '//div[@jsaction="pane.reviewChart.moreReviews"]//span'
            if await page.locator(review_count_xpath).count() > 0:
                try:
                    raw_count = await page.locator(review_count_xpath).first.inner_text()
                    raw_count = raw_count.split()[0].replace(',', '').strip()
                    business.reviews_count = int(raw_count)
                except (ValueError, IndexError, AttributeError):
                    business.reviews_count = None
            else:
                business.reviews_count = None

            # 6. Reviews Average Rating
            reviews_average_xpath = '//div[@jsaction="pane.reviewChart.moreReviews"]//div[@role="img"]'
            if await page.locator(reviews_average_xpath).count() > 0:
                try:
                    raw_avg = await page.locator(reviews_average_xpath).first.get_attribute('aria-label')
                    raw_avg = raw_avg.split()[0].replace(',', '.').strip()
                    business.reviews_average = float(raw_avg)
                except (ValueError, IndexError, AttributeError):
                    business.reviews_average = None
            else:
                business.reviews_average = None

            # 7. Category & Location
            parts = search_query.split(' in ')
            business.category = parts[0].strip() if len(parts) > 0 else search_query
            business.location = parts[-1].strip() if len(parts) > 1 else ""

            # 8. Coordinates
            lat, lon = extract_coordinates_from_url(page.url)
            business.latitude = lat
            business.longitude = lon

            progress_info["completed"] += 1
            print(f"[{progress_info['completed']}/{progress_info['total']}] Scraped: {business.name[:50]}")
            return business
            
        except (PlaywrightError, ValueError) as e:
            progress_info["completed"] += 1
            print(f"[{progress_info['completed']}/{progress_info['total']}] Error scraping details: {e}")
            return None
        finally:
            await page.close()

def load_search_queries(search_arg: str | None) -> list[str]:
    """Load search queries from CLI argument or input.txt."""
    if search_arg:
        return [search_arg]

    input_file_path = os.path.join(os.getcwd(), 'input.txt')
    if os.path.exists(input_file_path):
        with open(input_file_path, 'r', encoding='utf-8') as file:
            return [line.strip() for line in file if line.strip()]

    return []

async def run_scraper():
    # Force UTF-8 stdout
    sys.stdout.reconfigure(encoding='utf-8')
    
    # Argparse configuration
    parser = argparse.ArgumentParser(description="Async Google Maps Scraper with Parallel Processing.")
    parser.add_argument("-s", "--search", type=str, help="Search query (e.g. 'dentist in Indore')")
    parser.add_argument("-t", "--total", type=int, help="Total number of listings to scrape")
    parser.add_argument("-p", "--parallel", type=int, default=5, help="Number of parallel pages/tabs to run (default: 5)")
    parser.add_argument("-hl", "--headless", action="store_true", help="Run browser in headless mode (no window)")
    parser.add_argument("-m", "--mode", type=str, choices=["headless", "headful"], help="Override browser window visibility mode")
    
    args = parser.parse_args()
    
    # Determine headless mode
    # If -m is provided, it overrides --headless flag
    headless = True
    if args.mode:
        headless = (args.mode == "headless")
    else:
        headless = args.headless

    search_list = load_search_queries(args.search)
    if len(search_list) == 0:
        print('Error occurred: You must either pass the -s search argument, or add searches to input.txt')
        sys.exit()

    total = args.total if args.total else 1_000_000
    parallel_limit = args.parallel

    print(f"Configuration: Headless={headless} | Parallel Worker Pages={parallel_limit} | Target Total={total}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(
            locale="en-US", 
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        for search_for_index, search_for in enumerate(search_list):
            print(f"\n-----\nStarting Search [{search_for_index}]: {search_for}")

            # Open a search tab to find and scroll listings
            search_page = await context.new_page()
            print("Opening Google Maps search...")
            await search_page.goto("https://www.google.com/maps", timeout=40000)
            await search_page.wait_for_timeout(3000)

            search_box = search_page.locator('input#searchboxinput, input[name="q"], input[role="combobox"]')
            if await search_box.count() == 0:
                print("Could not find search input. Skipping query...")
                await search_page.close()
                continue

            await search_box.fill(search_for)
            await search_page.keyboard.press("Enter")
            await search_page.wait_for_timeout(6000)

            # Scrolling logic
            listing_selector = 'a[href*="/maps/place/"]'
            
            if await search_page.locator(listing_selector).count() > 0:
                with contextlib.suppress(PlaywrightError):
                    await search_page.locator(listing_selector).first.hover()

            previously_counted = 0
            while True:
                await search_page.mouse.wheel(0, 10000)
                await search_page.wait_for_timeout(3000)

                current_count = await search_page.locator(listing_selector).count()
                if current_count >= total:
                    print(f"Collected target count: {current_count} listings found.")
                    break
                else:
                    if current_count == previously_counted:
                        print(f"Reached end of list. Total listings found: {current_count}")
                        break
                    else:
                        previously_counted = current_count
                        print(f"Scrolling... Listings loaded: {current_count}", end='\r')

            # Gather URLs of listings
            listings = await search_page.locator(listing_selector).all()
            urls = []
            for listing in listings[:total]:
                href = await listing.get_attribute("href")
                if href:
                    if href.startswith("/"):
                        urls.append(f"https://www.google.com{href}")
                    else:
                        urls.append(href)

            print(f"\nClosing search tab. Starting detail extraction on {len(urls)} listings...")
            await search_page.close()

            # Scrape in parallel
            business_list = BusinessList()
            sem = asyncio.Semaphore(parallel_limit)
            progress_info = {"completed": 0, "total": len(urls)}

            tasks = [
                scrape_listing_details(context, url, search_for, sem, progress_info) 
                for url in urls
            ]
            
            results = await asyncio.gather(*tasks)

            # Process collected business results
            for business in results:
                if business:
                    business_list.add_business(business)

            # Save files
            filename = f"{search_for}".replace(' ', '_').replace(':', '').replace('/', '')
            business_list.save_to_excel(filename)
            business_list.save_to_csv(filename)
            print(f"Done! Scraped data saved to: {business_list.save_at}/{filename}.xlsx/.csv")

        await browser.close()

def main():
    try:
        asyncio.run(run_scraper())
    except (PlaywrightError, OSError, RuntimeError) as e:
        print(f"Fatal error: {e}")

if __name__ == "__main__":
    main()
