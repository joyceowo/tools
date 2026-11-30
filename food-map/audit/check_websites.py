"""Read public website clues; connectivity never proves ordering capability."""
import concurrent.futures
import datetime
import html.parser
import ipaddress
import json
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def public_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
        raise ValueError('Not a public HTTP website URL')
    for info in socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80)):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError('Non-public destination excluded')
    return url


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_title = False
        self.title = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'title':
            self.in_title = True
        if tag == 'a':
            href = dict(attrs).get('href', '')
            if any(x in href.lower() for x in ('nidin', 'ichef', 'quickclick', 'iding.tw', 'weiby', 'oddle', 'ocard', 'inline.app/order', 'ezorder', 'liff.line', 'line.me', 'lin.ee', 'foodpanda', 'ubereats', 'cinpos', 'order.', 'ordering')):
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)


def check(url):
    result = dict(url=url, http_status='', final_url='', page_title='', ordering_links=[], checked_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec='seconds'), error='')
    try:
        public_url(url)
        request = urllib.request.Request(url, headers={'User-Agent': 'FoodMapLocalAudit/1.0', 'Accept': 'text/html,application/xhtml+xml'})
        with urllib.request.build_opener(PublicRedirect).open(request, timeout=7) as response:
            result.update(http_status=response.status, final_url=response.url)
            if 'html' in response.headers.get('Content-Type', ''):
                body = response.read(512000).decode(response.headers.get_content_charset() or 'utf-8', errors='replace')
                page = Page()
                page.feed(body)
                result['page_title'] = ' '.join(''.join(page.title).split())[:300]
                result['ordering_links'] = list(dict.fromkeys(urllib.parse.urljoin(response.url, u) for u in page.links))[:40]
    except urllib.error.HTTPError as error:
        result.update(http_status=error.code, final_url=error.url, error=str(error))
    except Exception as error:
        result['error'] = str(error)[:300]
    return result


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    elements = json.loads((ROOT / 'osm-restaurants.json').read_text(encoding='utf-8'))['elements']
    by_url = {}
    for element in elements:
        tags = element.get('tags', {})
        for key in ('website', 'contact:website', 'url', 'contact:facebook', 'contact:line'):
            url = tags.get(key, '').strip()
            if url.startswith(('http://', 'https://')):
                by_url.setdefault(url, []).append(element['type'] + '-' + str(element['id']))
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(check, url): url for url in by_url}
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            row['osm_ids'] = list(dict.fromkeys(by_url[row['url']]))
            results.append(row)
            if len(results) % 20 == 0:
                print('Checked public website clues:', len(results), '/', len(by_url), flush=True)
            (ROOT / 'website-checks.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Completed:', len(results), 'unique website URLs. These are URL checks, not verified ordering services.')
