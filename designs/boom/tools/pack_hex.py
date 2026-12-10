import struct, subprocess, sys

def text_of(obj):
    d = open(obj,'rb').read()
    e_shoff = struct.unpack_from('<Q', d, 0x28)[0]
    esz = struct.unpack_from('<H', d, 0x3A)[0]
    n = struct.unpack_from('<H', d, 0x3C)[0]
    sidx = struct.unpack_from('<H', d, 0x3E)[0]
    def sh(i):
        return struct.unpack_from('<IIQQQQ', d, e_shoff + i*esz)
    stroff = sh(sidx)[4]
    def nm(x):
        e = d.index(b'\0', stroff+x); return d[stroff+x:e].decode()
    for i in range(n):
        name, typ, flags, addr, off, size = sh(i)
        if nm(name) == '.text':
            return d[off:off+size]
    raise SystemExit('no .text')

tag = sys.argv[1]
asm = sys.stdin.read()
open('/tmp/loop/%s.S' % tag, 'w').write(asm)
subprocess.run(['clang','--target=riscv64','-march=rv64gc','-mno-relax','-c','/tmp/loop/%s.S' % tag,'-o','/tmp/loop/%s.o' % tag], check=True)
t = text_of('/tmp/loop/%s.o' % tag)
words = []
for k in range(0, len(t), 8):
    words.append(int.from_bytes(t[k:k+8].ljust(8, b'\0'), 'little'))
words += [0]*16
open('/tmp/loop/%s.hex' % tag, 'w').write('\n'.join('%016x' % w for w in words) + '\n')
print(tag, 'bytes', len(t), 'words', len(words), ['%016x' % w for w in words[:2]])

