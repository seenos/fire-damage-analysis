"""Read only the project's optional .env; never execute it or print values."""
from pathlib import Path
import os
from project_paths import ROOT
KEYS = {'UPSTAGE_API_KEY','SOLAR_MODEL','VWORLD_API_KEY','VWORLD_DOMAIN','DATA_GO_KR_API_KEY','BLDG_HUB_API_KEY','KMA_API_KEY'}

def load_env(path=None):
    path = Path(path) if path else ROOT / '.env'
    if not path.is_file():
        return
    if path.stat().st_size > 65536:
        raise ValueError('.env exceeds size limit')
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line=line.strip()
        if not line or line.startswith('#') or '=' not in line: continue
        key,value=line.split('=',1);key=key.strip();value=value.strip()
        if key not in KEYS or not value: continue
        if len(value)>=2 and value[0]==value[-1] and value[0] in ('\"',"'"): value=value[1:-1]
        if value and not os.environ.get(key): os.environ[key]=value

def key_value(name):
    return os.environ.get(name,'').strip()

def configured(name):
    value=key_value(name)
    return bool(value and value.lower() not in {'your_key_here','your_api_key_here','changeme'} and not value.lower().startswith(('your_', '발급받은', '여기에')))
