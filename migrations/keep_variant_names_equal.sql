-- PostgreSQL calls this for each new or changed row, before it is saved. `NEW` is the row
-- as it will be, and `OLD` as it was. Used by the migrations 0020 and 0022.
CREATE FUNCTION keep_variant_names_equal() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.label := coalesce(NEW.label, NEW.name);
        NEW.name := NEW.label;
    ELSIF NEW.label IS DISTINCT FROM OLD.label THEN
        NEW.name := NEW.label;
    ELSE
        NEW.label := NEW.name;
    END IF;
    RETURN NEW;
END
$$
