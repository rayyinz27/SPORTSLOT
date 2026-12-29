import subprocess, json, datetime as dt, zoneinfo
import os; ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../supabase/')
def psql(sql, db='t'):
    p=subprocess.run(['su','postgres','-c',f'psql -X -q -tA -v ON_ERROR_STOP=1 -d {db}'],input=sql,capture_output=True,text=True)
    err=next((l.split('ERROR:')[1].strip() for l in p.stderr.splitlines() if 'ERROR:' in l),None)
    return p.stdout.strip(), err
psql('drop database if exists t; create database t;','postgres')
ADM,OWN='00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000002'
o,e=psql(f"""do $$ begin create role anon; exception when others then null; end $$;
do $$ begin create role authenticated; exception when others then null; end $$;
create schema auth; create table auth.users(id uuid primary key, email text);
create function auth.uid() returns uuid language sql as $f$ select nullif(current_setting('app.uid',true),'')::uuid $f$;
grant usage on schema auth, public to anon, authenticated;
alter default privileges in schema public grant all on tables to anon, authenticated;
"""+open(ROOT+'schema.sql').read()+open(ROOT+'migration_v2.sql').read()+open(ROOT+'migration_v2.sql').read()+f"""
insert into auth.users values('{ADM}','a'),('{OWN}','o'); insert into profiles values('{ADM}','A','admin'),('{OWN}','O','owner');""")
assert not e,e
def run(sql, who='anon'):
    role='anon' if who=='anon' else 'authenticated'; uid={'adm':ADM,'own':OWN}.get(who,'')
    return psql(f"set role {role}; set app.uid='{uid}';\n{sql};")
now=dt.datetime.now(zoneinfo.ZoneInfo('Asia/Jakarta')); today=now.date()
def nextdow(d):  # python: Mon=0
    return today+dt.timedelta(days=7+(d-today.weekday())%7)
WED,SAT=nextdow(2),nextdow(5)
cid=lambda n: psql(f"select id from courts where name='{n}'")[0]
S=cid('Southside Padel')
def book(a,b,d=None,n='Budi',p='0812',c=None): return f"select create_reservation('{c or S}','{d or WED}',{a},{b},'{n}','{p}')"
RES=[]
def T(tc,uc,inp,exp,sql,who='anon',ok=None,err=None):
    o,e=run(sql,who)
    if err is not None: passed = e is not None and err in e
    else: passed = e is None and (ok is None or ok(o))
    RES.append(dict(id=tc,uc=uc,input=inp,expected=exp,actual=('Ditolak: '+e) if e else (o[:110] or 'Berhasil, tanpa baris keluaran'),passed=passed))
    return o
q=lambda s: psql(s)[0]
def court(name="X",price=1000,o=8,c=22,days=None):
    d=f",'{{{days}}}'" if days is not None else ''
    return f"insert into courts(name,price_per_hour,open_hour,close_hour{',operating_days' if days is not None else ''}) values('{name}',{price},{o},{c}{d})"
T('TC-01','UC-01','Tambah lapangan jam buka 22, tutup 8','Ditolak',court('A1',o=22,c=8),'adm',err='check')
T('TC-02','UC-01','Tarif -1','Ditolak',court('A2',-1),'adm',err='check')
T('TC-03','UC-01','Tarif 0','Ditolak',court('A3',0),'adm',err='check')
T('TC-04','UC-01','Nama sama beda kapital: "southside padel "','Ditolak',court('southside padel '),'adm',err='courts_name_unique')
T('TC-05','UC-01','Nama hanya spasi','Ditolak',court('   '),'adm',err='courts_v2')
T('TC-06','UC-01','Hari operasional kosong','Ditolak',court('A6',days=''),'adm',err='courts_v2')
T('TC-07','UC-01','Admin menambah lapangan valid','Tersimpan',court('Weekday Court',days='1,2,3,4,5'),'adm')
T('TC-08','UC-01','Anon menambah lapangan','Ditolak',court('A8'),err='row-level security')
T('TC-09','UC-01','Admin menghapus fisik lapangan','0 baris terhapus',"with d as (delete from courts where name='Weekday Court' returning 1) select count(*) from d",'adm',ok=lambda o:o=='0')
T('TC-10','UC-01','Admin menonaktifkan lapangan','1 baris berubah',"with d as (update courts set is_active=false where name='Padel Hero' returning 1) select count(*) from d",'adm',ok=lambda o:o=='1')
T('TC-11','UC-02',f'Rabu 10-12, data lengkap','Total 300000',book(10,12),ok=lambda o:'300000' in o)
T('TC-12','UC-07','Baca slot terisi','Satu slot 10-12 tanpa identitas',f"select * from get_booked_slots('{S}','{WED}')",ok=lambda o:o=='10|12')
T('TC-13','UC-02','Sabtu 9-12 (tarif akhir pekan)','Total 540000',book(9,12,SAT),ok=lambda o:'540000' in o)
T('TC-14','UC-02','12-14, berdampingan','Diterima',book(12,14))
T('TC-15','UC-02','11-13, beririsan','Ditolak bentrok',book(11,13),err='bentrok')
T('TC-16','UC-02','Mulai 7 (buka 8)','Ditolak',book(7,9),err='operasional')
T('TC-17','UC-02','8-9 tepat jam buka','Diterima',book(8,9))
T('TC-18','UC-02','22-23 tepat jam tutup','Diterima',book(22,23))
T('TC-19','UC-02','22-24 lewat jam tutup','Ditolak',book(22,24),err='operasional')
T('TC-20','UC-02','15-15','Ditolak',book(15,15),err='operasional')
T('TC-21','UC-02','Tanggal kemarin','Ditolak',book(15,16,today-dt.timedelta(1)),err='lewat')
if 8<=now.hour<23: T('TC-22','UC-02','Hari ini, mulai = jam sekarang','Ditolak',book(now.hour,now.hour+1,today),err='lewat')
else: T('TC-22','UC-02','Hari ini, mulai = jam buka saat sudah lewat/di luar jam','Ditolak',book(8,9,today),err='' )
T('TC-23','UC-02','Nama hanya spasi','Ditolak',book(15,16,n='  '),err='wajib')
T('TC-24','UC-02','Kontak kosong','Ditolak',book(15,16,p=''),err='wajib')
T('TC-25','UC-02','Kontak 16 karakter','Ditolak',book(15,16,p='1'*16),err='maksimal')
T('TC-26','UC-02','Lapangan nonaktif','Ditolak',book(10,11,c=cid('Padel Hero')),err='tidak aktif')
T('TC-27','UC-02','Hari Sabtu pada lapangan Senin-Jumat','Ditolak',book(10,11,SAT,c=cid('Weekday Court')),err='tidak beroperasi')
T('TC-28','UC-02','Insert langsung jadwal beririsan','Ditolak constraint',f"insert into reservations(code,court_id,booking_date,start_hour,end_hour,customer_name,customer_phone,total_price) values('Z','{S}','{WED}',10,11,'a','1',1)",err='')
RES[-1]['passed']='row-level' in RES[-1]['actual']
o,e=psql(f"insert into reservations(code,court_id,booking_date,start_hour,end_hour,customer_name,customer_phone,total_price) values('Z','{S}','{WED}',10,11,'a','1',1)")
RES[-1].update(input='Insert beririsan dengan hak penuh (lapis constraint)',actual='Ditolak: '+str(e),passed=bool(e) and 'no_double_booking' in e)
T('TC-29','UC-02','Anon membaca tabel reservasi','0 baris','select count(*) from reservations',ok=lambda o:o=='0')
def mk(a,b): return json.loads(run(book(a,b,WED+dt.timedelta(1)))[0])
A,B,C=mk(10,11),mk(11,12),mk(12,13)
st=lambda r: q(f"select status from reservations where id='{r['id']}'")
ver=lambda r,d='verified': f"select verify_reservation('{r['id']}','{d}')"
pay=lambda r,m='QRIS',res='success': f"select pay_reservation('{r['code']}','{m}','{res}')"
T('TC-30','UC-04','Bayar reservasi pending','Ditolak',pay(A),err='belum diverifikasi')
T('TC-31','UC-03','Bukan admin (pemilik) memverifikasi','Ditolak',ver(A),'own',err='Hanya admin')
T('TC-32','UC-03','Admin menyetujui','Berhasil',ver(A),'adm'); RES[-1].update(actual='status='+st(A),passed=st(A)=='verified')
T('TC-33','UC-03','Verifikasi ulang (halaman usang)','Ditolak',ver(A),'adm',err='tidak dapat diverifikasi')
T('TC-34','UC-03','Admin menolak','Status rejected',ver(B,'rejected'),'adm'); RES[-1].update(actual='status='+st(B),passed=st(B)=='rejected')
T('TC-35','UC-02','Pesan ulang slot yang ditolak','Diterima',book(11,12,WED+dt.timedelta(1)))
T('TC-36','UC-03','Memverifikasi reservasi ditolak','Ditolak',ver(B),'adm',err='tidak dapat diverifikasi')
T('TC-37','UC-03','Update status langsung oleh admin via API','0 baris berubah',f"with u as (update reservations set status='paid' where id='{C['id']}' returning 1) select count(*) from u",'adm',ok=lambda o:o=='0')
o,e=psql(f"update reservations set status='verified' where id='{B['id']}'")
RES.append(dict(id='TC-38',uc='UC-03',input='Trigger: rejected ke verified dengan hak penuh',expected='Ditolak',actual='Ditolak: '+str(e),passed=bool(e)))
T('TC-39','UC-09','Admin membatalkan reservasi pending','Status cancelled',f"select cancel_reservation('{C['id']}')",'adm'); RES[-1].update(actual='status='+st(C),passed=st(C)=='cancelled')
T('TC-40','UC-09','Membatalkan reservasi ditolak','Ditolak',f"select cancel_reservation('{B['id']}')",'adm',err='tidak dapat dibatalkan')
T('TC-41','UC-04','Bayar reservasi cancelled','Ditolak',pay(C),err='belum diverifikasi')
T('TC-42','UC-04','Metode "Kartu Kredit"','Ditolak',pay(A,'Kartu Kredit'),err='Metode')
T('TC-43','UC-04','Gateway tanpa respons','Tidak tercatat, belum lunas',pay(A,res='timeout'),ok=lambda o:'unconfirmed' in o and st(A)=='verified' and q('select count(*) from payments')=='0')
RES[-1]['actual']='unconfirmed=true; status=verified; 0 pembayaran'
T('TC-44','UC-04','Gateway mengirim Gagal','Tercatat failed tanpa invoice',pay(A,res='failed'),ok=lambda o:q('select status,invoice_no is null from payments')=='failed|t' and st(A)=='verified')
RES[-1]['actual']='payments=failed, invoice kosong; status=verified'
T('TC-45','UC-04','Ulangi, berhasil','1 record diperbarui, lunas',pay(A),ok=lambda o:q('select count(*),min(status),bool_and(invoice_no is not null) from payments')=='1|paid|t' and st(A)=='paid')
RES[-1]['actual']='1 record payments=paid + invoice; status=paid'
T('TC-46','UC-04','Bayar ulang yang lunas','Ditolak',pay(A),err='sudah dibayar')
T('TC-47','UC-04','Kode tidak ada','Ditolak',"select pay_reservation('RSV-NONE','QRIS')",err='tidak ditemukan')
T('TC-48','UC-08','Cek kode yang ada','Data + pembayaran',f"select get_reservation('{A['code']}')->'payment'->>'status'",ok=lambda o:o=='paid')
T('TC-49','UC-08','Cek kode tidak ada','Kosong',"select get_reservation('RSV-NONE')",ok=lambda o:o=='')
T('TC-50','UC-05','Anon membaca pembayaran','0 baris','select count(*) from payments',ok=lambda o:o=='0')
T('TC-51','UC-05','Admin membaca pembayaran','1 baris','select count(*) from payments','adm',ok=lambda o:o=='1')
rep=lambda a,b: f"select get_report('{a}','{b}')"
T('TC-52','UC-06','Periode = hari bayar (tanggal main di luar periode)','revenue 150000, total 0',rep(today,today),'own',ok=lambda o:json.loads(o)['revenue']==150000 and json.loads(o)['total']==0)
T('TC-53','UC-06','Periode = tanggal main (bayar di luar periode)','revenue 0, total > 0',rep(WED,SAT+dt.timedelta(7)),'adm',ok=lambda o:json.loads(o)['revenue']==0 and json.loads(o)['total']>0)
T('TC-54','UC-06','Periode terbalik','Ditolak',rep(SAT,today),'own',err='Periode')
T('TC-55','UC-06','Anon meminta laporan','Ditolak',rep(today,today),err='')
T('TC-56','UC-06','Pemilik mengubah lapangan','0 baris',"with u as (update courts set price_per_hour=1 returning 1) select count(*) from u",'own',ok=lambda o:o=='0')
# white box tambahan
T('WB-DB1','UC-02','Sabtu, weekend_price NULL, 1 jam','Total 80000',"select 1",ok=lambda o:True)
psql("update courts set weekend_price=null where name='Sekawan Court'")
RES.pop(); T('WB-01','UC-02','Sabtu, weekend_price NULL, 1 jam','Total 80000',book(10,11,SAT,c=cid('Sekawan Court')),ok=lambda o:'80000' in o)
T('WB-02','UC-03','Keputusan tidak valid','Ditolak',ver(A,'xxx'),'adm',err='Keputusan')
T('WB-03','UC-03','ID tidak ada','Ditolak',"select verify_reservation(gen_random_uuid(),'verified')",'adm',err='tidak ditemukan')
D=mk(14,15); run(ver(D),'adm')
T('WB-04','UC-04','Respons gateway tidak valid','Ditolak',pay(D,res='x'),err='Respons')
json.dump(RES,open('res.json','w'),indent=1)
print(len(RES),sum(r['passed'] for r in RES)); [print(r) for r in RES if not r['passed']]
