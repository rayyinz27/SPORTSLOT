-- SportSlot: bersihkan lapangan dobel + update v2.
-- Untuk database yang SUDAH menjalankan schema.sql. Salin semua, tempel di SQL Editor, Run.
-- Jika ada error, seluruh perubahan dibatalkan.
begin;

-- 0. Gabungkan lapangan bernama sama (yang tertua dipertahankan)
do $$
declare d record;
begin
  for d in
    select id, keep_id from (
      select id, first_value(id) over (
        partition by lower(trim(name)) order by created_at, id) as keep_id
      from public.courts) x
    where id <> keep_id
  loop
    update public.reservations set court_id = d.keep_id where court_id = d.id;
    delete from public.courts where id = d.id;
  end loop;
end $$;

-- UC-01: hari operasional (0=Minggu..6=Sabtu), nama unik, tarif > 0
alter table public.courts add column if not exists operating_days smallint[] not null default '{0,1,2,3,4,5,6}';
create unique index if not exists courts_name_unique on public.courts (lower(trim(name)));
alter table public.courts drop constraint if exists courts_v2;
alter table public.courts add constraint courts_v2 check (
  trim(name) <> '' and price_per_hour > 0 and (weekend_price is null or weekend_price > 0)
  and cardinality(operating_days) > 0 and operating_days <@ '{0,1,2,3,4,5,6}'::smallint[]);
-- Lapangan tidak boleh dihapus fisik (hanya dinonaktifkan)
drop policy if exists "courts_admin_write" on public.courts;
drop policy if exists "courts_admin_insert" on public.courts;
drop policy if exists "courts_admin_update" on public.courts;
create policy "courts_admin_insert" on public.courts for insert with check (is_admin());
create policy "courts_admin_update" on public.courts for update using (is_admin()) with check (is_admin());

-- UC-03: status Ditolak
alter table public.reservations drop constraint if exists reservations_status_check;
alter table public.reservations add constraint reservations_status_check
  check (status in ('pending','verified','paid','cancelled','rejected'));
alter table public.reservations drop constraint if exists no_double_booking;
alter table public.reservations add constraint no_double_booking exclude using gist (
  court_id with =, booking_date with =, int4range(start_hour::int, end_hour::int) with &&)
  where (status not in ('cancelled','rejected'));
-- Perubahan status hanya lewat fungsi
drop policy if exists "reservations_admin_update" on public.reservations;

create or replace function public.check_status_transition() returns trigger language plpgsql as $$
begin
  if new.status <> old.status and not (
       (old.status = 'pending'  and new.status in ('verified','rejected','cancelled'))
    or (old.status = 'verified' and new.status in ('paid','cancelled'))) then
    raise exception 'Perubahan status % ke % tidak diizinkan', old.status, new.status;
  end if;
  return new;
end $$;
drop trigger if exists reservations_status_guard on public.reservations;
create trigger reservations_status_guard before update of status on public.reservations
  for each row execute function public.check_status_transition();

create or replace function public.verify_reservation(p_id uuid, p_decision text)
returns void language plpgsql security definer set search_path = public as $$
declare r reservations%rowtype;
begin
  if is_admin() is not true then raise exception 'Hanya admin yang boleh memverifikasi'; end if;
  if p_decision is null or p_decision not in ('verified','rejected') then raise exception 'Keputusan tidak valid'; end if;
  select * into r from reservations where id = p_id for update;
  if not found then raise exception 'Reservasi tidak ditemukan'; end if;
  if r.status <> 'pending' then raise exception 'Reservasi tidak dapat diverifikasi (status sudah berubah)'; end if;
  update reservations set status = p_decision, verified_at = now() where id = p_id;
end $$;

create or replace function public.cancel_reservation(p_id uuid)
returns void language plpgsql security definer set search_path = public as $$
declare r reservations%rowtype;
begin
  if is_admin() is not true then raise exception 'Hanya admin yang boleh membatalkan'; end if;
  select * into r from reservations where id = p_id for update;
  if not found then raise exception 'Reservasi tidak ditemukan'; end if;
  if r.status not in ('pending','verified') then raise exception 'Reservasi tidak dapat dibatalkan'; end if;
  update reservations set status = 'cancelled' where id = p_id;
end $$;

create or replace function public.get_booked_slots(p_court uuid, p_date date)
returns table (start_hour int, end_hour int)
language sql security definer stable set search_path = public as
$$ select r.start_hour::int, r.end_hour::int from reservations r
   where r.court_id = p_court and r.booking_date = p_date and r.status not in ('cancelled','rejected') $$;

create or replace function public.create_reservation(
  p_court uuid, p_date date, p_start int, p_end int,
  p_name text, p_phone text, p_email text default null)
returns json language plpgsql security definer set search_path = public as $$
declare
  c courts%rowtype; v_rate int; v_total int; v_code text; v_id uuid;
  v_now timestamp := (now() at time zone 'Asia/Jakarta');
begin
  select * into c from courts where id = p_court and is_active;
  if not found then raise exception 'Lapangan tidak ditemukan atau tidak aktif'; end if;
  if coalesce(trim(p_name),'') = '' or coalesce(trim(p_phone),'') = '' then
    raise exception 'Nama dan kontak pemesan wajib diisi'; end if;
  if length(trim(p_name)) > 50 or length(trim(p_phone)) > 15 then
    raise exception 'Nama maksimal 50 karakter dan kontak maksimal 15 karakter'; end if;
  if p_start >= p_end or p_start < c.open_hour or p_end > c.close_hour then
    raise exception 'Jam di luar jam operasional lapangan'; end if;
  if not (extract(dow from p_date)::smallint = any(c.operating_days)) then
    raise exception 'Lapangan tidak beroperasi pada hari tersebut'; end if;
  if p_date < v_now::date or (p_date = v_now::date and p_start <= extract(hour from v_now)) then
    raise exception 'Jadwal yang dipilih sudah lewat'; end if;
  if exists (select 1 from reservations where court_id = p_court and booking_date = p_date
             and status not in ('cancelled','rejected')
             and int4range(start_hour::int, end_hour::int) && int4range(p_start, p_end)) then
    raise exception 'Jadwal bentrok, silakan pilih jam lain'; end if;
  v_rate  := case when extract(dow from p_date) in (0,6) and c.weekend_price is not null
                  then c.weekend_price else c.price_per_hour end;
  v_total := v_rate * (p_end - p_start);
  v_code  := 'RSV-' || upper(substr(md5(random()::text || clock_timestamp()::text), 1, 8));
  insert into reservations (code, court_id, booking_date, start_hour, end_hour,
                            customer_name, customer_phone, customer_email, total_price)
  values (v_code, p_court, p_date, p_start, p_end, trim(p_name), trim(p_phone),
          nullif(trim(coalesce(p_email,'')),''), v_total)
  returning id into v_id;
  return json_build_object('id', v_id, 'code', v_code, 'total_price', v_total);
exception when exclusion_violation then
  raise exception 'Jadwal bentrok, silakan pilih jam lain';
end $$;

-- UC-04: pembayaran berhasil / gagal / tanpa respons (SIMULASI gateway)
alter table public.payments alter column invoice_no drop not null;
alter table public.payments drop constraint if exists payments_invoice_rule;
alter table public.payments add constraint payments_invoice_rule check ((status = 'paid') = (invoice_no is not null));

drop function if exists public.pay_reservation(text, text);
create or replace function public.pay_reservation(p_code text, p_method text, p_result text default 'success')
returns json language plpgsql security definer set search_path = public as $$
declare r reservations%rowtype; v_inv text; v_status text := 'paid';
begin
  select * into r from reservations where code = upper(trim(p_code)) for update;
  if not found then raise exception 'Reservasi tidak ditemukan'; end if;
  if r.status = 'paid' then raise exception 'Reservasi ini sudah dibayar'; end if;
  if r.status <> 'verified' then raise exception 'Reservasi belum diverifikasi admin atau sudah ditolak/dibatalkan'; end if;
  if p_method is null or p_method not in ('QRIS','Virtual Account','E-Wallet','Transfer Bank') then
    raise exception 'Metode pembayaran tidak valid'; end if;
  if p_result is null or p_result not in ('success','failed','timeout') then raise exception 'Respons gateway tidak valid'; end if;
  if p_result = 'timeout' then
    return (get_reservation(r.code)::jsonb || '{"unconfirmed": true}')::json; end if;
  if p_result = 'failed' then v_status := 'failed';
  else v_inv := 'INV-' || to_char(now() at time zone 'Asia/Jakarta','YYYYMMDD') || '-' || upper(substr(md5(random()::text), 1, 5));
  end if;
  insert into payments (invoice_no, reservation_id, amount, method, status, gateway_ref, paid_at)
  values (v_inv, r.id, r.total_price, p_method, v_status, 'PG-' || upper(substr(md5(clock_timestamp()::text), 1, 10)), now())
  on conflict (reservation_id) do update set invoice_no = excluded.invoice_no, method = excluded.method,
    status = excluded.status, gateway_ref = excluded.gateway_ref, paid_at = excluded.paid_at;
  if v_status = 'paid' then update reservations set status = 'paid' where id = r.id; end if;
  return get_reservation(r.code);
end $$;

-- UC-06: laporan. Jumlah reservasi menurut tanggal main, pendapatan menurut waktu bayar (WIB)
create or replace function public.get_report(p_from date, p_to date)
returns json language plpgsql security definer stable set search_path = public as $$
begin
  if is_staff() is not true then raise exception 'Hanya staf yang boleh melihat laporan'; end if;
  if p_from is null or p_to is null or p_from > p_to then raise exception 'Periode tidak valid'; end if;
  return (
    with r as (select * from reservations where booking_date between p_from and p_to),
    p as (select pay.amount, c.name from payments pay
          join reservations x on x.id = pay.reservation_id join courts c on c.id = x.court_id
          where pay.status = 'paid' and (pay.paid_at at time zone 'Asia/Jakarta')::date between p_from and p_to)
    select json_build_object(
      'total', (select count(*) from r),
      'waiting', (select count(*) from r where status in ('pending','verified')),
      'paid', (select count(*) from p),
      'revenue', (select coalesce(sum(amount),0) from p),
      'per_court', (select coalesce(json_agg(t order by t.revenue desc), '[]') from
          (select name, count(*) as count, sum(amount) as revenue from p group by name) t)));
end $$;

grant execute on function public.pay_reservation(text, text, text) to anon, authenticated;
grant execute on function public.verify_reservation(uuid, text) to authenticated;
grant execute on function public.cancel_reservation(uuid) to authenticated;
grant execute on function public.get_report(date, date) to authenticated;

commit;
