from .db import execute, query
import sys

def migrate():
    print("--- Starting Database Migration ---")
    
    try:
        # 1. Enable pgvector extension
        print("Checking for pgvector extension...")
        execute("CREATE EXTENSION IF NOT EXISTS vector;")
        
        # 2. Check if table exists and update it
        print("Updating 'document_chunks' table for HuggingFace (384 dimensions)...")
        # We use a try/except here in case the table doesn't exist yet
        try:
            execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(384);")
            print("Successfully updated embedding column to 384 dimensions.")
        except Exception as e:
            print(f"Note: Could not alter table (it might not exist yet): {e}")

        # 3. Verify
        res = query("SELECT extname FROM pg_extension WHERE extname = 'vector';")
        if res:
            print("Verification SUCCESS: pgvector is active.")
        
    except Exception as e:
        print(f"ERROR during migration: {e}")
        sys.exit(1)

    print("--- Migration Complete! ---")

if __name__ == "__main__":
    migrate()
