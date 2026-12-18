-- Row-level security for the agents, enforced inside Lakebase (Postgres) — the database the agents actually read.
--
-- Rule: an agent session can read (and act on) ONLY the record of the caller it verified. Not "the agent is told to", not "the MCP
-- code checks": the MCP app's Postgres role has no access to the serving tables at all. It can only
--   1. identify a caller by the hash of their DNI          → agent_api.identify_by_national_id()   (minimal fields, no profile)
--   2. verify them with the hash of their PIN               → agent_api.verify_identity()           → a session grant (random, 30 min)
--   3. read through security-barrier views that return only the rows of the customer bound to that grant
--      (current_setting('viewo.session_grant') → agent_api.session_customer()).
-- A grant can only be minted by a correct PIN, so an agent that asks for another customer_id — prompt injection, a wrong argument,
-- a bug — gets zero rows, and the write tools refuse to act. No grant = no rows (fails closed).
--
-- Why views and not CREATE POLICY: the synced tables (serving.*) are owned by the Lakebase sync writer role, and only a table owner can
-- enable Postgres RLS on it. The views are owned by the deployer and keep working across SNAPSHOT refreshes (the parent table survives;
-- only its partition is swapped).
--
-- Applied by scripts/lakebase_setup.py (idempotent) with :mcp_role = the MCP app's service principal.

CREATE SCHEMA IF NOT EXISTS agent_api;
REVOKE ALL ON SCHEMA agent_api FROM PUBLIC;

-- Verified sessions: only the grant's SHA-256 is stored. Written only by verify_identity() (SECURITY DEFINER).
CREATE TABLE IF NOT EXISTS agent_api.verified_sessions (
  grant_hash text PRIMARY KEY,
  customer_id text NOT NULL,
  conversation_id text,
  verified_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_api.auth_attempts (
  attempt_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id text NOT NULL,
  conversation_id text,
  verified boolean NOT NULL,
  locked boolean NOT NULL DEFAULT false,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS auth_attempts_customer ON agent_api.auth_attempts (customer_id, at);
REVOKE ALL ON agent_api.verified_sessions, agent_api.auth_attempts FROM PUBLIC;

-- The customer bound to the grant of the current transaction (NULL without a valid grant).
CREATE OR REPLACE FUNCTION agent_api.session_customer() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, agent_api AS $$
  SELECT customer_id FROM agent_api.verified_sessions
  WHERE grant_hash = encode(sha256(convert_to(coalesce(current_setting('viewo.session_grant', true), ''), 'UTF8')), 'hex')
    AND expires_at > now()
$$;

-- Step 1 · identify by DNI hash: returns only what is needed to greet and ask for the PIN.
CREATE OR REPLACE FUNCTION agent_api.identify_by_national_id(p_national_id_hash text)
RETURNS TABLE (customer_id text, first_name text, segment text, value_tier text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, serving AS $$
  SELECT customer_id, first_name, segment, value_tier FROM serving.customer_360 WHERE national_id_hash = p_national_id_hash LIMIT 1
$$;

-- Step 2 · verify the PIN hash. Correct → a new random grant bound to this customer (returned once, stored hashed). Wrong → NULL.
-- 5 failed attempts in 15 minutes lock the customer out of self-service verification (the attempt is logged, never the PIN).
CREATE OR REPLACE FUNCTION agent_api.verify_identity(p_customer_id text, p_pin_hash text, p_conversation_id text)
RETURNS text
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, agent_api, serving AS $$
DECLARE
  ok boolean;
  grant_value text;
BEGIN
  IF (SELECT count(*) FROM agent_api.auth_attempts
      WHERE customer_id = p_customer_id AND NOT verified AND at > now() - interval '15 minutes') >= 5 THEN
    INSERT INTO agent_api.auth_attempts (customer_id, conversation_id, verified, locked) VALUES (p_customer_id, p_conversation_id, false, true);
    RETURN NULL;
  END IF;
  SELECT pin_hash = p_pin_hash INTO ok FROM serving.customer_360 WHERE customer_id = p_customer_id;
  INSERT INTO agent_api.auth_attempts (customer_id, conversation_id, verified) VALUES (p_customer_id, p_conversation_id, coalesce(ok, false));
  IF NOT coalesce(ok, false) THEN
    RETURN NULL;
  END IF;
  grant_value := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
  INSERT INTO agent_api.verified_sessions (grant_hash, customer_id, conversation_id, expires_at)
  VALUES (encode(sha256(convert_to(grant_value, 'UTF8')), 'hex'), p_customer_id, p_conversation_id, now() + interval '30 minutes');
  DELETE FROM agent_api.verified_sessions WHERE expires_at < now() - interval '1 day';
  RETURN grant_value;
END $$;

-- Aggregate, customer-free lookups the agents need across the base (blast radius of a known issue) and the supervisor console.
CREATE OR REPLACE FUNCTION agent_api.known_issue_exposure(p_model text, p_firmware text)
RETURNS TABLE (known_issue_id text, known_issue_symptom text, known_issue_resolution text, remote_fix_success_rate double precision,
               routers_currently_affected bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, serving AS $$
  SELECT known_issue_id, known_issue_symptom, known_issue_resolution, remote_fix_success_rate::double precision,
         count(*) FILTER (WHERE wifi_led = 'off')
  FROM serving.router_status
  WHERE model = p_model AND firmware_version = p_firmware AND known_issue_id IS NOT NULL
  GROUP BY 1, 2, 3, 4
$$;

CREATE OR REPLACE FUNCTION agent_api.serving_health() RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, serving AS $$ SELECT count(*) FROM serving.customer_360 $$;

CREATE OR REPLACE FUNCTION agent_api.demo_router_state(p_router_serial text)
RETURNS TABLE (router_serial text, wifi_led text, firmware_version text, known_issue_id text, last_event_ts timestamptz, events_48h_json text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, serving AS $$
  SELECT router_serial, wifi_led, firmware_version, known_issue_id, last_event_ts, events_48h_json
  FROM serving.router_status WHERE router_serial = p_router_serial
$$;

-- Security-barrier views: the only way the MCP role reads customer data. Each returns the verified caller's rows, nothing else.
CREATE OR REPLACE VIEW agent_api.customer_360 WITH (security_barrier) AS
  SELECT * FROM serving.customer_360 WHERE customer_id = agent_api.session_customer();
CREATE OR REPLACE VIEW agent_api.billing_invoices WITH (security_barrier) AS
  SELECT * FROM serving.billing_invoices WHERE customer_id = agent_api.session_customer();
CREATE OR REPLACE VIEW agent_api.billing_cdrs WITH (security_barrier) AS
  SELECT * FROM serving.billing_cdrs WHERE customer_id = agent_api.session_customer();
CREATE OR REPLACE VIEW agent_api.router_status WITH (security_barrier) AS
  SELECT * FROM serving.router_status WHERE customer_id = agent_api.session_customer();

CREATE OR REPLACE VIEW agent_api.churn_scores WITH (security_barrier) AS
  SELECT * FROM serving.churn_scores WHERE customer_id = agent_api.session_customer();

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA agent_api FROM PUBLIC;
