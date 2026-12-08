"""Scheduled background collection, isolated from the trading process."""
import logging
from logging.handlers import RotatingFileHandler
from .config import home
from .polymarket import collect
def main():
    root=home();root.mkdir(parents=True,exist_ok=True)
    logger=logging.getLogger('polymarket');logger.setLevel(logging.INFO)
    handler=RotatingFileHandler(root/'polymarket.log',maxBytes=500000,backupCount=3,encoding='utf-8')
    logger.addHandler(handler)
    try:
        result=collect(root);logger.info(result)
    finally:
        logger.removeHandler(handler);handler.close()
if __name__=='__main__':main()
