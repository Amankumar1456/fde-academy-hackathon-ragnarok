-- Run once in the Supabase SQL editor. The assistant writes only to this table, never to the claims database.
create table if not exists assistant_memory (
  id bigserial primary key,
  user_id text not null,
  role text not null,
  conversation_id text,
  question text not null,
  answer text,            -- null when the answer held live data: it is re-fetched, never replayed
  claim_no text,
  kind text,              -- which tool answered: status, payable, documents, refusal ...
  volatile boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists assistant_memory_user on assistant_memory (user_id, role, created_at desc);
create index if not exists assistant_memory_conv on assistant_memory (conversation_id, user_id, created_at desc);
alter table assistant_memory enable row level security;  -- only the service key (server side) can read or write
