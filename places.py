"""Opt-in BYOK official Google Places API (New) connector.

Zero paid calls occur unless the CEO explicitly configures their own Google Cloud
Places API key (via .data/places.json or LPM_GOOGLE_PLACES_KEY). The raw key is
never logged, never stored in SQLite, and never returned to the browser.
"""
from datetime import datetime, timedelta, timezone
import difflib
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

import identity
import research

IST = timezone(timedelta(hours=5, minutes=30))
ENDPOINT = 'https://places.googleapis.com/v1/places:searchText'
FIELD_MASK = ','.join((
    'places.id',
    'places.displayName',
    'places.formattedAddress',
    'places.websiteUri',
    'places.googleMapsUri',
    'places.rating',
    'places.userRatingCount',
    'places.primaryTypeDisplayName',
    'places.businessStatus',
))
DEFAULT_DAILY_CAP = 50
_KEY_RE = re.compile(r'^[A-Za-z0-9_\-]{20,128}$')
_ID_RE = re.compile(r'^[A-Za-z0-9_\-]{4,120}$')
_LOCK = threading.Lock()
_OPENER = build_opener()


def _today_ist(now=None):
    return datetime.fromtimestamp(now if now is not None else time.time(), IST).strftime('%Y-%m-%d')


def _default_cfg_path():
    return Path(__file__).resolve().parent / '.data' / 'places.json'


def _usage_path(cfg_path):
    return Path(cfg_path).with_name('places_usage.json')


def _mask_key(key):
    if not key:
        return ''
    return '••••' + key[-4:]


def _clean_url(raw):
    val = str(raw or '').strip()
    if not val or len(val) > 250 or any(ch.isspace() for ch in val):
        return ''
    try:
        p = urlsplit(val)
    except ValueError:
        return ''
    if p.scheme in ('http', 'https') and p.hostname and p.username is None and p.password is None:
        return val
    return ''


def _read_usage(cfg_path, now=None):
    up = _usage_path(cfg_path)
    today = _today_ist(now)
    if not up.is_file():
        return today, 0
    try:
        obj = json.loads(up.read_text(encoding='utf-8'))
        if obj.get('date') == today and type(obj.get('count')) is int and obj['count'] >= 0:
            return today, obj['count']
    except (OSError, ValueError, TypeError):
        pass
    return today, 0


def _bump_usage(cfg_path, now=None):
    today, count = _read_usage(cfg_path, now)
    up = _usage_path(cfg_path)
    up.parent.mkdir(parents=True, exist_ok=True)
    tmp = up.with_suffix('.tmp')
    tmp.write_text(json.dumps({'date': today, 'count': count + 1}), encoding='utf-8')
    tmp.replace(up)
    identity.restrict_private_path(up)
    return count + 1


def load_config(cfg_path=None):
    """Return (api_key, daily_cap, source). source is 'env', 'file', or ''."""
    env_key = os.environ.get('LPM_GOOGLE_PLACES_KEY', '').strip()
    cap = DEFAULT_DAILY_CAP
    path = Path(cfg_path) if cfg_path is not None else _default_cfg_path()
    file_key = ''
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                fk = str(raw.get('api_key') or '').strip()
                if _KEY_RE.match(fk):
                    file_key = fk
                dc = raw.get('daily_cap')
                if type(dc) is int and 1 <= dc <= 500:
                    cap = dc
        except (OSError, ValueError, TypeError):
            pass
    if env_key and _KEY_RE.match(env_key):
        return env_key, cap, 'env'
    if file_key:
        return file_key, cap, 'file'
    return '', cap, ''


def public_status(cfg_path=None, now=None):
    """Safe non-secret status object suitable for /api/office."""
    path = Path(cfg_path) if cfg_path is not None else _default_cfg_path()
    key, cap, source = load_config(path)
    _, used = _read_usage(path, now)
    return {
        'configured': bool(key),
        'source': source,
        'masked_key': _mask_key(key),
        'daily_cap': cap,
        'used_today': used,
    }


def save_config(api_key, daily_cap=DEFAULT_DAILY_CAP, cfg_path=None):
    """Persist CEO's BYOK Google Places API key securely in .data/places.json."""
    if not isinstance(api_key, str):
        raise ValueError('Enter a valid Google Places API key.')
    key = api_key.strip()
    if not _KEY_RE.match(key):
        raise ValueError('API key format looks invalid (20–128 letters, digits, _ or -).')
    if type(daily_cap) is not int or not 1 <= daily_cap <= 500:
        raise ValueError('Daily search cap must be an integer between 1 and 500.')
    path = Path(cfg_path) if cfg_path is not None else _default_cfg_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps({'api_key': key, 'daily_cap': daily_cap}), encoding='utf-8')
    tmp.replace(path)
    identity.restrict_private_path(path)
    return public_status(path)


def clear_config(cfg_path=None):
    path = Path(cfg_path) if cfg_path is not None else _default_cfg_path()
    if path.is_file():
        path.unlink()
    return public_status(path)


def _format_results(payload, existing):
    out = []
    for p in (payload.get('places') or []):
        pid = str(p.get('id') or '').strip()
        dn = p.get('displayName') or {}
        name = str(dn.get('text') if isinstance(dn, dict) else dn or '').strip()
        if not pid or not _ID_RE.match(pid) or not name or len(name) > 120:
            continue
        pt = p.get('primaryTypeDisplayName') or {}
        category = str(pt.get('text') if isinstance(pt, dict) else pt or '').strip()[:80]
        address = research._redact_contacts(str(p.get('formattedAddress') or '').strip())[:200]
        website = _clean_url(p.get('websiteUri'))
        maps_uri = _clean_url(p.get('googleMapsUri'))
        rating = p.get('rating')
        rating = round(float(rating), 1) if isinstance(rating, (int, float)) else None
        rcount = p.get('userRatingCount')
        rcount = int(rcount) if isinstance(rcount, int) and rcount >= 0 else None
        nkey = identity.normalize_org_name(name)
        dup_match = ''
        dnc_match = ''
        if nkey:
            for ok, orig, perm in existing:
                if ok and (ok == nkey or difflib.SequenceMatcher(None, nkey, ok).ratio() >= 0.86):
                    if perm == 'BLOCKED':
                        dnc_match = orig
                        break
                    if not dup_match:
                        dup_match = orig
        out.append({
            'place_id': pid,
            'name': name,
            'category': category,
            'address': address,
            'website': website,
            'maps_uri': maps_uri,
            'rating': rating,
            'review_count': rcount,
            'business_status': str(p.get('businessStatus') or '').strip()[:40],
            'duplicate_of': dup_match,
            'dnc_match': dnc_match,
        })
    return out


def search_places(db, user, query, max_results=10, *, cfg_path=None, opener=None, now=None):
    """Run one official Google Places API (New) Text Search using the workspace BYOK key."""
    if user['role'] not in identity.MANAGERS:
        raise PermissionError()
    q = str(query or '').strip()
    if not 3 <= len(q) <= 120:
        raise ValueError('Enter a search query (3–120 characters), e.g. "hospitals in Vijayawada".')
    if type(max_results) is not int or not 1 <= max_results <= 20:
        raise ValueError('Choose between 1 and 20 results per search.')
    path = Path(cfg_path) if cfg_path is not None else _default_cfg_path()
    with _LOCK:
        key, cap, _ = load_config(path)
        if not key:
            raise ValueError('Google Places API key is not configured. Ask the CEO to add a BYOK key first.')
        _, used = _read_usage(path, now)
        if used >= cap:
            raise ValueError(f'Daily Google Places search cap reached ({used}/{cap}). Try tomorrow or raise the cap.')
        used_after = _bump_usage(path, now)

    body = json.dumps({'textQuery': q, 'pageSize': max_results}).encode('utf-8')
    req = Request(
        ENDPOINT,
        data=body,
        method='POST',
        headers={
            'Content-Type': 'application/json',
            'X-Goog-Api-Key': key,
            'X-Goog-FieldMask': FIELD_MASK,
            'User-Agent': research.USER_AGENT,
        },
    )
    op = opener or _OPENER
    try:
        with op.open(req, timeout=15) as resp:
            raw = resp.read(250_000)
        payload = json.loads(raw.decode('utf-8'))
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise ValueError('Google Places rejected the API key (check Places API (New) is enabled and billing/restrictions allow it).') from exc
        if exc.code == 429:
            raise ValueError('Google Places rate limit hit. Wait a moment and retry.') from exc
        raise ValueError(f'Google Places API returned HTTP {exc.code}.') from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise ValueError('Could not reach Google Places API. Check internet connectivity and retry.') from exc

    existing = [
        (identity.normalize_org_name(r['name']), r['name'], r['permission'])
        for r in db.execute('SELECT name,permission FROM lead WHERE workspace=?', (user['workspace'],))
    ]
    results = _format_results(payload, existing)
    return {'results': results, 'used_today': used_after, 'daily_cap': cap}


def import_selected(db, user, items):
    """Import operator-selected Google Places listings as real organisation leads."""
    if user['role'] not in identity.MANAGERS:
        raise PermissionError()
    if not isinstance(items, list) or not 1 <= len(items) <= 20:
        raise ValueError('Select between 1 and 20 places to import.')
    ws = user['workspace']
    existing = [
        (identity.normalize_org_name(r['name']), r['name'], r['permission'])
        for r in db.execute('SELECT name,permission FROM lead WHERE workspace=?', (ws,))
    ]
    now = int(time.time())
    added = 0
    skipped_dnc = []
    skipped_dup = []
    with db:
        for item in items:
            if not isinstance(item, dict):
                continue
            pid = str(item.get('place_id') or '').strip()
            name = str(item.get('name') or '').strip()[:120]
            if not _ID_RE.match(pid) or not name:
                continue
            nkey = identity.normalize_org_name(name)
            if not nkey:
                continue
            dnc_hit = next((orig for ok, orig, perm in existing if perm == 'BLOCKED' and ok and (ok == nkey or difflib.SequenceMatcher(None, nkey, ok).ratio() >= 0.86)), '')
            if dnc_hit:
                skipped_dnc.append(name)
                continue
            dup_hit = next((orig for ok, orig, perm in existing if perm != 'BLOCKED' and ok and (ok == nkey or difflib.SequenceMatcher(None, nkey, ok).ratio() >= 0.86)), '')
            if dup_hit:
                skipped_dup.append(name)
                continue
            lid = 'gplaces:' + pid
            cur = db.execute(
                'INSERT OR IGNORE INTO lead(workspace,id,name,source,created_at) VALUES(?,?,?,?,?)',
                (ws, lid, name, 'Google Places', now),
            )
            if not cur.rowcount:
                skipped_dup.append(name)
                continue
            meta = []
            cat = str(item.get('category') or '').strip()[:80]
            addr = research._redact_contacts(str(item.get('address') or '').strip())[:160]
            web = _clean_url(item.get('website'))
            muri = _clean_url(item.get('maps_uri'))
            if cat: meta.append(cat)
            if addr: meta.append(addr)
            if isinstance(item.get('rating'), (int, float)):
                meta.append(f"Rating {round(float(item['rating']), 1)}")
            if web: meta.append(f'Website: {web}')
            elif muri: meta.append(muri)
            detail = f"{name} (Google Places)" + (' · ' + ' · '.join(meta) if meta else '')
            identity.audit(db, user, 'LEAD_ADDED', detail[:480], lid)
            existing.append((nkey, name, 'UNKNOWN'))
            added += 1
    return {'added': added, 'skipped_dnc': skipped_dnc, 'skipped_dup': skipped_dup}
