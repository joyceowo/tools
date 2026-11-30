"""Reuse reviewed identities; new evidence or explicit rechecks may reopen them."""
import re
import unicodedata


def identity_key(name, branch, address):
    def norm(value):
        return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', str(value or '')).lower())
    address = re.sub(r'^\d{3,6}', '', str(address or '').strip())
    if not norm(name) or not norm(address):
        return ''
    return '|'.join(map(norm, (name, branch, address)))


def previous_review(seed, registry):
    rows = registry.get('records', [])
    exact = [r for r in rows if r['id'] == seed['id']]
    if exact:
        return exact[0]
    key = identity_key(seed.get('name'), seed.get('branch'), seed.get('address'))
    matches = [r for r in rows if key and key in r.get('identity_keys', [])]
    return matches[0] if len(matches) == 1 else None


def skip_known_unqualified(seed, registry, extra_urls=()):
    old = previous_review(seed, registry)
    if not old or old.get('qualification_status') != 'confirmed_unqualified':
        return False
    proof = old.get('negative_confirmation') or {}
    if proof.get('basis') not in ('owner_statement', 'official_notice') or not all(proof.get(k) for k in ('evidence', 'sources', 'checked_at')):
        return False
    # Unknown URLs are new evidence; never suppress their first investigation.
    urls = set(seed.get('urls', [])) | set(extra_urls)
    return urls.issubset(set(old.get('known_urls', [])))
