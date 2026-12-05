import csv
import hashlib
import io
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup