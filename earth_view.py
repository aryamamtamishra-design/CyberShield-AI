"""Self-contained Earth view. NASA Blue Marble Next Generation via basemap-data
(bmng.jpg, resized to 2048 x 1024). https://www.nasa.gov/image-article/blue-marble-next-generation/
"""
import base64
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent

@lru_cache(maxsize=1)
def template():
    image = base64.b64encode((ROOT/'earth.jpg').read_bytes()).decode('ascii')
    return (ROOT/'globe.html').read_text(encoding='utf8').replace('__IMAGE__',image)

def globe(points, *, countries=False, compact=False):
    import streamlit as st
    if hasattr(st,"iframe"):
        html=st.iframe
    else:
        from streamlit.components.v1 import html
    title = 'COUNTRY CLUES' if countries else 'PLACE MENTIONS'
    if not points:
        title='EARTH VIEW'
    payload = json.dumps(points, ensure_ascii=True, allow_nan=False).replace('<',r'\u003c')
    source=template().replace('__TITLE__',title).replace('__POINTS__',payload)
    if compact:
        source=source.replace('<main>', '<main class="compact">')
    html(source,height=292 if compact else 470)

@lru_cache(maxsize=1)
def anchors():
    from clues import norm
    from geonamescache import GeonamesCache
    db = GeonamesCache()
    countries = db.get_countries()
    result = {}
    for city in db.get_cities().values():
        country = countries.get(city['countrycode'])
        if not country or not country['capital']:
            continue
        iso = country['iso3']
        score = (norm(country['capital'])==norm(city['name']),city['population'])
        if iso not in result or result[iso][0]<score:
            result[iso] = (score,city['latitude'],city['longitude'])
    return result

def country_points(regions):
    lookup = anchors()
    return [(f"{r['Country']} · {r['Clues']}",*lookup[r['ISO']][1:])
            for r in regions if r['ISO'] in lookup]
