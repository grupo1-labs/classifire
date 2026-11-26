"""Lee las fuentes (source_v1.dbf) de los productos EMS: fecha y sensor de cada imagen."""
import struct, sys, glob
def read_dbf(path):
    with open(path,'rb') as f:
        hdr=f.read(32); n=struct.unpack('<I',hdr[4:8])[0]; hl=struct.unpack('<H',hdr[8:10])[0]; rl=struct.unpack('<H',hdr[10:12])[0]
        fields=[]
        while True:
            b=f.read(32)
            if b[0]==0x0D: break
            fields.append((b[:11].split(b'\0')[0].decode(), b[11:12].decode(), b[16]))
        f.seek(hl); rows=[]
        for _ in range(n):
            r=f.read(rl); pos=1; d={}
            for name,t,l in fields:
                d[name]=r[pos:pos+l].decode('latin1').strip(); pos+=l
            rows.append(d)
    return rows
for p in sys.argv[1:]:
    for f in sorted(glob.glob(p+'/*source_v1.dbf')):
        print('==',p.split('/')[-1])
        for r in read_dbf(f):
            print('  ', {k:v for k,v in r.items() if v and k.lower() in ('src_id','or_src_id','src_name','sensor','src_date','src_time','acq_date','acq_time','resolution','res','src_type','sensor_res','name','or_src_name','src_desc','acq_dt','date','src_res')} or {k:v for k,v in list(r.items())[:12]})
