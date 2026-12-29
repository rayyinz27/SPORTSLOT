-- Jalankan sekali di Supabase SQL Editor untuk mengaktifkan upload foto lapangan.
-- Bucket dibuat public agar foto dapat ditampilkan di halaman pelanggan.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('court-images', 'court-images', true, 5242880, array['image/jpeg','image/png','image/webp','image/gif'])
on conflict (id) do update set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

-- Semua pengunjung boleh membaca foto lapangan.
drop policy if exists "court_images_public_read" on storage.objects;
create policy "court_images_public_read"
on storage.objects for select
using (bucket_id = 'court-images');

-- Hanya admin SportSlot yang boleh mengunggah foto.
drop policy if exists "court_images_admin_insert" on storage.objects;
create policy "court_images_admin_insert"
on storage.objects for insert to authenticated
with check (bucket_id = 'court-images' and public.is_admin());
