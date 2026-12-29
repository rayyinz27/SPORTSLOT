'use client';
import { useCallback, useEffect, useState } from 'react';
import { Plus, Pencil, Power, Loader2, X } from 'lucide-react';
import { supabase } from '@/lib/supabase';
import { rupiah, pad, SPORTS, DAYS } from '@/lib/utils';
import CourtImage from '@/components/CourtImage';

const EMPTY = { name: '', sport: 'Padel', city: '', surface: 'Grass', setting: 'Indoor', description: '', image_url: '', price_per_hour: 100000, weekend_price: '', open_hour: 8, close_hour: 22, rating: 4.5, is_active: true, operating_days: [0, 1, 2, 3, 4, 5, 6] };

export default function CourtsAdmin() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(null);
  const [err, setErr] = useState('');
  const [saving, setSaving] = useState(false);
  const [ok, setOk] = useState('');
  const [imageFile, setImageFile] = useState(null);
  const [imagePreview, setImagePreview] = useState('');

  const load = useCallback(async () => {
    const { data } = await supabase.from('courts').select('*').order('created_at', { ascending: false });
    setRows(data || []); setLoading(false);
  }, []);
  useEffect(() => { load(); }, [load]);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });

  const chooseImage = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) { setErr('File harus berupa gambar.'); e.target.value = ''; return; }
    if (file.size > 5 * 1024 * 1024) { setErr('Ukuran gambar maksimal 5 MB.'); e.target.value = ''; return; }
    setErr(''); setImageFile(file); setImagePreview(URL.createObjectURL(file));
  };

  const save = async (e) => {
    e.preventDefault(); setSaving(true); setErr(''); setOk('');
    if (!form.name.trim()) { setSaving(false); return setErr('Nama lapangan wajib diisi.'); }
    if (!form.operating_days.length) { setSaving(false); return setErr('Pilih minimal satu hari operasional.'); }
    let uploadedImageUrl = form.image_url || null;
    if (imageFile) {
      const extension = imageFile.name.split('.').pop()?.toLowerCase() || 'jpg';
      const filePath = `courts/${globalThis.crypto.randomUUID()}.${extension}`;
      const { error: uploadError } = await supabase.storage.from('court-images').upload(filePath, imageFile, {
        cacheControl: '3600', upsert: false, contentType: imageFile.type,
      });
      if (uploadError) { setSaving(false); return setErr(`Gagal mengunggah gambar: ${uploadError.message}. Pastikan bucket court-images sudah dibuat dan policy Storage sudah dipasang.`); }
      const { data: publicData } = supabase.storage.from('court-images').getPublicUrl(filePath);
      uploadedImageUrl = publicData.publicUrl;
    }
    const p = {
      name: form.name.trim(), operating_days: form.operating_days, sport: form.sport, city: form.city, surface: form.surface, setting: form.setting,
      description: form.description, image_url: uploadedImageUrl,
      price_per_hour: Number(form.price_per_hour), weekend_price: form.weekend_price === '' || form.weekend_price === null ? null : Number(form.weekend_price),
      open_hour: Number(form.open_hour), close_hour: Number(form.close_hour), rating: Number(form.rating), is_active: form.is_active,
    };
    const { data, error } = form.id
      ? await supabase.from('courts').update(p).eq('id', form.id).select('id')
      : await supabase.from('courts').insert(p).select('id');
    setSaving(false);
    if (error) return setErr(error.code === '23505' ? 'Nama lapangan sudah dipakai.' : error.message);
    if (!data?.length) return setErr('Lapangan tidak ditemukan.');
    setForm(null); setImageFile(null); setImagePreview(''); setOk('Data lapangan berhasil disimpan.'); load();
  };

  const toggleActive = async (c) => {
    if (!confirm(`${c.is_active ? 'Nonaktifkan' : 'Aktifkan'} lapangan "${c.name}"?`)) return;
    setOk('');
    const { data, error } = await supabase.from('courts').update({ is_active: !c.is_active }).eq('id', c.id).select('id');
    if (error || !data?.length) return alert(error?.message || 'Lapangan tidak ditemukan.');
    setOk('Status lapangan diperbarui.'); load();
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div><h1 className="text-2xl font-extrabold">Data Lapangan</h1><p className="text-sm text-neutral-400">Kelola lapangan, jadwal operasional, dan tarif.</p></div>
        <button onClick={() => { setErr(''); setImageFile(null); setImagePreview(''); setForm({ ...EMPTY }); }} className="btn-primary"><Plus size={16} />Tambah</button>
      </div>

      {ok && <p className="rounded-xl bg-brand/10 p-3 text-sm text-brand">{ok}</p>}

      {loading ? <div className="grid place-items-center py-16 text-neutral-500"><Loader2 className="animate-spin" /></div> : (
        <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {rows.map((c) => (
            <div key={c.id} className="card flex gap-3 p-3">
              <CourtImage src={c.image_url} alt={c.name} className="h-24 w-24 shrink-0 rounded-xl" />
              <div className="flex min-w-0 flex-1 flex-col justify-between">
                <div>
                  <p className="truncate font-bold">{c.name} {!c.is_active && <span className="ml-1 rounded-full bg-neutral-700 px-2 py-0.5 text-[10px]">Nonaktif</span>}</p>
                  <p className="text-xs text-neutral-400">{c.sport} · {c.city} · {c.setting}</p>
                  <p className="text-xs text-neutral-400">{pad(c.open_hour)} - {pad(c.close_hour === 24 ? 0 : c.close_hour)}</p>
                  <p className="text-sm font-bold">{rupiah(c.price_per_hour)}<span className="text-[10px] font-normal text-neutral-500"> /jam{c.weekend_price ? ` · weekend ${rupiah(c.weekend_price)}` : ''}</span></p>
                </div>
                <div className="mt-2 flex gap-2">
                  <button onClick={() => { setErr(''); setImageFile(null); setImagePreview(''); setForm({ ...c, image_url: c.image_url || '', weekend_price: c.weekend_price ?? '' }); }} className="btn-ghost !px-3 !py-1.5 text-xs"><Pencil size={13} />Ubah</button>
                  <button onClick={() => toggleActive(c)} className="btn-danger !px-3 !py-1.5 text-xs"><Power size={13} />{c.is_active ? 'Nonaktifkan' : 'Aktifkan'}</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {form && (
        <div className="fixed inset-0 z-50 grid place-items-end bg-black/70 backdrop-blur-sm sm:place-items-center">
          <form onSubmit={save} className="max-h-[92vh] w-full overflow-y-auto rounded-t-3xl border border-white/10 bg-neutral-950 p-5 sm:max-w-2xl sm:rounded-3xl sm:p-7">
            <div className="mb-5 flex items-center justify-between"><h2 className="text-lg font-bold">{form.id ? 'Ubah Lapangan' : 'Tambah Lapangan'}</h2><button type="button" onClick={() => { setForm(null); setImageFile(null); setImagePreview(''); }} className="text-neutral-400"><X /></button></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2"><label className="label">Nama lapangan *</label><input required className="input" value={form.name} onChange={set('name')} /></div>
              <div><label className="label">Olahraga</label><select className="input" value={form.sport} onChange={set('sport')}>{SPORTS.map((s) => <option key={s}>{s}</option>)}</select></div>
              <div><label className="label">Kota</label><input className="input" value={form.city} onChange={set('city')} /></div>
              <div><label className="label">Permukaan</label><input className="input" value={form.surface} onChange={set('surface')} placeholder="Grass / Vinyl / Parquet" /></div>
              <div><label className="label">Tipe</label><select className="input" value={form.setting} onChange={set('setting')}><option>Indoor</option><option>Outdoor</option></select></div>
              <div><label className="label">Tarif / jam (Rp) *</label><input required type="number" min="1" className="input" value={form.price_per_hour} onChange={set('price_per_hour')} /></div>
              <div><label className="label">Tarif akhir pekan (Rp)</label><input type="number" min="1" className="input" value={form.weekend_price} onChange={set('weekend_price')} placeholder="Kosongkan = sama" /></div>
              <div><label className="label">Jam buka</label><input type="number" min="0" max="23" className="input" value={form.open_hour} onChange={set('open_hour')} /></div>
              <div><label className="label">Jam tutup</label><input type="number" min="1" max="24" className="input" value={form.close_hour} onChange={set('close_hour')} /></div>
              <div className="sm:col-span-2"><p className="label">Hari operasional *</p><div className="flex flex-wrap gap-3">{DAYS.map((d, i) => (
                <label key={d} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={form.operating_days.includes(i)} onChange={() => setForm({ ...form, operating_days: form.operating_days.includes(i) ? form.operating_days.filter((x) => x !== i) : [...form.operating_days, i].sort() })} />{d}</label>))}</div></div>
              <div><label className="label">Rating</label><input type="number" step="0.1" min="0" max="5" className="input" value={form.rating} onChange={set('rating')} /></div>
              <div className="sm:col-span-2"><label className="label">Foto lapangan</label><input type="file" accept="image/*" onChange={chooseImage} className="input file:mr-3 file:rounded-lg file:border-0 file:bg-brand file:px-3 file:py-2 file:text-xs file:font-bold file:text-black" /><p className="mt-1 text-xs text-neutral-500">Pilih gambar dari perangkat (JPG, PNG, WEBP; maksimal 5 MB).</p>{(imagePreview || form.image_url) && <div className="mt-3 flex items-center gap-3"><img src={imagePreview || form.image_url} alt="Preview foto lapangan" className="h-24 w-36 rounded-xl border border-white/10 object-cover" /><span className="text-xs text-neutral-400">{imageFile ? imageFile.name : 'Foto saat ini'}</span></div>}</div>
              <div className="sm:col-span-2"><label className="label">Deskripsi</label><textarea rows={3} className="input" value={form.description || ''} onChange={set('description')} /></div>
              <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={form.is_active} onChange={set('is_active')} className="h-4 w-4 accent-[#d7ff00]" />Aktif (tampil untuk pelanggan)</label>
            </div>
            {err && <p className="mt-4 rounded-xl bg-red-500/10 p-3 text-xs text-red-400">{err}</p>}
            <div className="mt-6 flex justify-end gap-2"><button type="button" onClick={() => setForm(null)} className="btn-ghost">Batal</button><button disabled={saving} className="btn-primary">{saving ? <Loader2 size={16} className="animate-spin" /> : 'Simpan'}</button></div>
          </form>
        </div>
      )}
    </div>
  );
}
