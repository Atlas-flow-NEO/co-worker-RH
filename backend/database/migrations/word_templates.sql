-- Templates imported from Word keep their original file; generated documents keep their filled Word / PDF.
ALTER TABLE rh.document_templates ADD COLUMN IF NOT EXISTS source_path TEXT;
ALTER TABLE rh.generated_documents ADD COLUMN IF NOT EXISTS file_path TEXT;
NOTIFY pgrst, 'reload schema';
