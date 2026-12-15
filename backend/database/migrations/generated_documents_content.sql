-- Generated documents: the app stores the document in "content" (older setups named it content_html).
ALTER TABLE rh.generated_documents ADD COLUMN IF NOT EXISTS content TEXT;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'rh' AND table_name = 'generated_documents' AND column_name = 'content_html') THEN
    UPDATE rh.generated_documents SET content = content_html WHERE content IS NULL;
  END IF;
END $$;
NOTIFY pgrst, 'reload schema';
