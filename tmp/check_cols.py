import os
from supabase import create_client, Client

SUPABASE_URL = "https://kgzbixgmunmbgzlegobb.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "***REMOVED***")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

try:
    # Intenta obtener una fila para ver las columnas
    res = supabase.table("businesses").select("*").limit(1).execute()
    if res.data:
        print(f"Columnas disponibles en businesses: {res.data[0].keys()}")
    else:
        print("La tabla businesses está vacía.")
except Exception as e:
    print(f"Error accediendo a businesses: {e}")
