"""DACN25WW: pinned, offline-only firmware research helpers."""
from pathlib import Path
import hashlib, json, struct, uuid, lzma

EXE_SHA = '73aa4c485fca2bf903473fa5231fdca8da434f90767e140c33c9ccdee9535b27'
BIOS_SHA = '76342bc1652ae2fbeaa5ec0008bde9bf6ca23d41a5a8a2aaeef9a5b8907599bd'
DXE_SHA = '47b9963260fde8922627d4cb66bead023fdb231102939fc06cbcedf852009180'
MODULE_SHA = '23e4f2cd025d81e158bde8130147cf5a81db9003705be35fc4cfe424d6ecfe11'
GUID = 'fe3542fe-c1d3-4ef8-657c-8048606ff670'
SETUP_GUID = 'a04a27f4-df00-4d42-b552-39511302113d'
SECTION = 0x201080
MODULE = 0x3f3100
MODULE_SIZE = 225696
FFS = 0x3f2f48
FV = 0x10

# Exact forms and options observed in this specific SetupUtility PE image.
QUESTIONS = (
    ('Lenovo Fast Boot', 0x21c, 0x19e02, 0x0009, 1, 0, (0,1)),
    ('ISP PCI Device Selection', 0x12b, 0x1d08c, 0x0063, 1, 2, (0,1,2)),
)
class Stop(ValueError): pass

def require(ok, msg):
    if not ok: raise Stop(msg)

def sha(b): return hashlib.sha256(b).hexdigest()
def pinned(b,digest,label): require(sha(b)==digest, f'{label}: SHA256 mismatch; refusing unknown input')
def u16(b,p): return struct.unpack_from('<H',b,p)[0]
def u32(b,p): return struct.unpack_from('<I',b,p)[0]
def u24(b,p): return int.from_bytes(b[p:p+3],'little')
def load(p): return Path(p).read_bytes()
def write_new(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f: f.write(b)
def json_new(p,obj): write_new(p,(json.dumps(obj,indent=2,ensure_ascii=False)+'\n').encode())

def pe_info(b):
    require(len(b)>64 and b[:2]==b'MZ','Not a PE file')
    p=u32(b,60);require(p+152<=len(b) and b[p:p+4]==b'PE\0\0','Invalid PE header')
    require(u16(b,p+24)==0x10b and u16(b,p+4)==0x14c,'Not IA32 PE32')
    o=p+24; require(u32(b,o+92)>=5,'Missing PE directories')
    cert,size=struct.unpack_from('<II',b,o+96+4*8)
    if size:
        require(cert%8==0 and cert+size<=len(b) and size>=8,'Bad certificate range')
        require(8<=u32(b,cert)<=size,'Bad certificate record')
    return {'machine':'IA32','subsystem':u16(b,o+68),'certificate_offset':cert,'certificate_size':size,'certificate_present':bool(size),'signature_verified':False}

def unpack_dxe(b):
    pinned(b,BIOS_SHA,'bios.bin'); require(b'DACN25WW' in b,'Firmware identity missing')
    info=pe_info(b);require(info['certificate_present'],'Expected certificate directory missing')
    off=SECTION; sz=u24(b,off)
    require(b[off+3]==2 and b[off+4:off+20]==uuid.UUID('ee4e5898-3914-4259-9d6e-dc7bd79403cf').bytes_le,'Unexpected LZMA section')
    data_off=u16(b,off+20);require(data_off==24 and off+sz<=len(b),'Invalid section bounds')
    d=lzma.decompress(b[off+data_off:off+sz],format=lzma.FORMAT_ALONE,memlimit=128*1024*1024)
    pinned(d,DXE_SHA,'Decompressed DXE'); verify_fv(d)
    m=d[MODULE:MODULE+MODULE_SIZE];pinned(m,MODULE_SHA,'SetupUtility');pe_info(m)
    return d,m,info

def verify_fv(d):
    require(len(d)==5099536 and d[FV+40:FV+44]==b'_FVH','Wrong DXE volume')
    sz=struct.unpack_from('<Q',d,FV+32)[0]; h=u16(d,FV+48)
    require(56<=h<=sz<=len(d)-FV and h%2==0,'Bad FV bounds')
    require(sum(struct.unpack_from('<'+'H'*(h//2),d,FV))%65536==0,'Bad FV header checksum')
    require(d[FFS:FFS+16]==uuid.UUID(GUID).bytes_le,'Wrong FFS GUID')
    fsz=u24(d,FFS+20); require(FFS+fsz<=FV+sz and FFS+24<MODULE<MODULE+MODULE_SIZE<=FFS+fsz,'Bad FFS bounds')
    # PI header checksum excludes State and file checksum. This image uses fixed 0xAA data checksum.
    header=bytearray(d[FFS:FFS+24]);header[17]=header[23]=0
    require(sum(header)%256==0,'Bad SetupUtility FFS header checksum')
    require(not d[FFS+19]&0x40 and d[FFS+17]==0xaa,'Unexpected FFS checksum policy')
    require(d[MODULE-1]==0x10 and u24(d,MODULE-4)==MODULE_SIZE+4,'Bad PE32 section size/type')
    return {'fv_offset':FV,'fv_size':sz,'ffs_offset':FFS,'ffs_size':fsz,'module_offset':MODULE,'module_size':MODULE_SIZE,'ffs_guid':GUID}

def options(m,q):
    name,off,p,qid,old,new,vals=q
    require(m[p:p+2]==b'\x05\x91' and u16(m,p+6)==qid and u16(m,p+8)==0x1234 and u16(m,p+10)==off,f'{name}: wrong IFR question/varstore')
    require(m[p+13]&3==0,'Expected one-byte numeric question')
    rows={};j=p+17
    while m[j:j+2]==b'\x09\x07':
        require(m[j+5]==0,'Unexpected IFR option type')
        v=m[j+6];require(v not in rows,'Duplicate IFR option');rows[v]=(j+4,m[j+4]);j+=7
    require(m[j:j+2]==b'\x29\x02' and tuple(rows)==vals,f'{name}: option layout changed')
    require(all(flags in (0,0x10) for _,flags in rows.values()),'Unexpected option flags')
    return rows

def default(m,q):
    ds=[v for v,(_,f) in options(m,q).items() if f&0x10]
    require(len(ds)==1,'Expected exactly one standard default')
    return ds[0]

def patch_module(m):
    pinned(m,MODULE_SHA,'SetupUtility'); out=bytearray(m);changes=[]
    for q in QUESTIONS:
        name,off,p,qid,old,new,vals=q
        require(default(m,q)==old,f'{name}: unexpected original default')
        rows=options(m,q)
        for v,after in ((old,0),(new,0x10)):
            index,before=rows[v];out[index]=after
            changes.append({'setting':name,'setup_offset':hex(off),'module_offset':hex(index),'decoded_dxe_offset':hex(MODULE+index),'option_value':v,'old_flags':before,'new_flags':after})
    out=bytes(out)
    verify_module(m,out)
    return out,changes

def verify_module(original,modified):
    pinned(original,MODULE_SHA,'Original SetupUtility');require(len(original)==len(modified),'Changed PE size')
    allowed={}
    for q in QUESTIONS:
        name,off,p,qid,old,new,vals=q
        require(default(original,q)==old and default(modified,q)==new,f'{name}: unexpected defaults')
        a=options(original,q); b=options(modified,q)
        for v in vals:
            require(a[v][0]==b[v][0],'Changed option position')
            if v in (old,new):allowed[a[v][0]]=(0x10,0) if v==old else (0,0x10)
    diffs={i:(a,b) for i,(a,b) in enumerate(zip(original,modified)) if a!=b}
    require(diffs==allowed,'Unexpected module byte differences')
    require(pe_info(original)==pe_info(modified),'PE metadata changed')
    return diffs

def verify_dxe(original,modified):
    pinned(original,DXE_SHA,'Original DXE');require(len(original)==len(modified),'Changed DXE size')
    verify_fv(original);verify_fv(modified)
    diffs=verify_module(original[MODULE:MODULE+MODULE_SIZE],modified[MODULE:MODULE+MODULE_SIZE])
    require(original[:MODULE]==modified[:MODULE] and original[MODULE+MODULE_SIZE:]==modified[MODULE+MODULE_SIZE:],'Changed bytes outside SetupUtility')
    return diffs

def setup_report(path):
    data=load(path);require(len(data)==704 and data[:4]==b'\x07\0\0\0','Expected 704-byte efivarfs Setup copy')
    return {'sha256':sha(data),'guid':SETUP_GUID,'length':len(data),'payload_length':700,'values':{name:{'offset':hex(off),'value':data[4+off]} for name,off in [('Fast Boot',0x21c),('ISP Enable',0x12a),('ISP Selection',0x12b),('SD Card Support',0x154)]},'note':'Read-only snapshot. IFR ISP form declares 530 bytes, not 700; layout correspondence remains an unresolved caveat.'}
