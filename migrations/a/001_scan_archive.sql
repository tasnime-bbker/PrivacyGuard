begin;

create table public.scan_sessions (
    id uuid primary key,
    user_id uuid not null,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null default (now() + interval '30 days'),
    archive_state text not null default 'pending' check (archive_state in ('pending', 'complete', 'failed', 'deleting')),
    archive_error text,
    file_manifest jsonb not null default '{}'::jsonb,
    excluded_files jsonb not null default '[]'::jsonb,
    unique (id, user_id)
);

create index scan_sessions_expiry_idx on public.scan_sessions (expires_at);
create index scan_sessions_owner_idx on public.scan_sessions (user_id, created_at desc);

create table public.candidates (
    session_id uuid not null,
    user_id uuid not null,
    id text not null,
    platform text not null,
    payload jsonb not null,
    primary key (session_id, id),
    foreign key (session_id, user_id) references public.scan_sessions (id, user_id) on delete cascade
);

create table public.scrape_results (
    session_id uuid not null,
    user_id uuid not null,
    id uuid not null,
    platform text not null,
    url text not null,
    collected_at timestamptz not null,
    content_hash text not null check (content_hash ~ '^[a-f0-9]{64}$'),
    output jsonb not null,
    primary key (session_id, id),
    foreign key (session_id, user_id) references public.scan_sessions (id, user_id) on delete cascade
);

alter table public.scan_sessions enable row level security;
alter table public.candidates enable row level security;
alter table public.scrape_results enable row level security;
revoke all on public.scan_sessions, public.candidates, public.scrape_results from anon, authenticated;
grant select, insert, update, delete on public.scan_sessions, public.candidates, public.scrape_results to service_role;

insert into storage.buckets (id, name, public) values ('scan-artifacts', 'scan-artifacts', false)
on conflict (id) do update set public = false;
-- No browser policies for this bucket. The API verifies the owner before reading or deleting it.
create policy "Protect scan archive from direct client access" on storage.objects
as restrictive for all to anon, authenticated
using (bucket_id <> 'scan-artifacts') with check (bucket_id <> 'scan-artifacts');

commit;
