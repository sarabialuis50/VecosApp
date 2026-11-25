import os
from supabase import create_client, Client

SUPABASE_URL = "https://kgzbixgmunmbgzlegobb.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "***REMOVED***")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

try:
    res = supabase.table("negocios").select("*").limit(1).execute()
    if res.data:
        cols = sorted(list(res.data[0].keys()))
        for c in cols:
            print(c)
except Exception as e:
    print(f"Error: {e}")
