-- A new Supabase Auth account must NOT get a role by itself. The old trigger gave every new account the 'hr' role:
-- with sign-ups open on the public key, anyone could have created an account and opened the HR screens.
-- Now the trigger only creates the profile; roles are given in Atam › Utilisateurs. Safe to run again.
CREATE OR REPLACE FUNCTION rh.handle_new_user()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = rh, public AS $$
BEGIN
  INSERT INTO rh.profiles (user_id, full_name, email)
  VALUES (NEW.id, NEW.raw_user_meta_data->>'full_name', lower(NEW.email))
  ON CONFLICT DO NOTHING;
  RETURN NEW;
END;
$$;
