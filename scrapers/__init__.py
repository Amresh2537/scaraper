"""
Scraper registry.

Maps retailer keys to their scraper classes.  Import SCRAPER_REGISTRY in
main.py to get the full catalogue.  Adding a new retailer only requires
creating the scraper module and registering it here.
"""

from scrapers.westelm import WestElmScraper
from scrapers.crateandbarrel import CrateAndBarrelScraper
from scrapers.article import ArticleScraper
from scrapers.hm import HMScraper
from scrapers.johnlewis import JohnLewisScraper
from scrapers.zara import ZaraScraper
from scrapers.serenaandlily import SerenaAndLilyScraper
from scrapers.roomandboard import RoomAndBoardScraper
from scrapers.luluandgeorgia import LuluAndGeorgiaScraper
from scrapers.allmodern import AllModernScraper
from scrapers.birchlane import BirchLaneScraper
from scrapers.worldmarket import WorldMarketScraper
from scrapers.anthropologie import AnthropologieScraper
from scrapers.next_scraper import NextScraper

SCRAPER_REGISTRY: dict[str, type] = {
    "westelm":        WestElmScraper,
    "crateandbarrel": CrateAndBarrelScraper,
    "article":        ArticleScraper,
    "hm":             HMScraper,
    "johnlewis":      JohnLewisScraper,
    "zara":           ZaraScraper,
    "serenaandlily":  SerenaAndLilyScraper,
    "roomandboard":   RoomAndBoardScraper,
    "luluandgeorgia": LuluAndGeorgiaScraper,
    "allmodern":      AllModernScraper,
    "birchlane":      BirchLaneScraper,
    "worldmarket":    WorldMarketScraper,
    "anthropologie":  AnthropologieScraper,
    "next":           NextScraper,
}

__all__ = ["SCRAPER_REGISTRY"]
