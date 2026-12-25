"""Fetch the public, pinned course dataset without overwriting other files."""
import hashlib
from urllib.parse import quote
from urllib.request import urlopen
from analysis.analyze import DATA, HASH

URL = ('https://raw.githubusercontent.com/minkipper/apriori-solar-fire-mining/'
       'fd54d2215133e922f3a9c29fac060acfb4765203/final/data/' + quote(DATA.name))

def main():
    if DATA.exists():
        payload = DATA.read_bytes()
    else:
        with urlopen(URL, timeout=120) as response:
            payload = response.read(30_000_000)
    if hashlib.sha256(payload).hexdigest() != HASH:
        raise ValueError('Dataset checksum mismatch. Check docs/reproduction.md')
    if not DATA.exists():
        DATA.parent.mkdir(parents=True, exist_ok=True)
        with DATA.open('xb') as f:
            f.write(payload)
    print('Verified:', DATA.name)

if __name__ == '__main__':
    main()
