"""Shows what is inside an .spd file, without changing it.
python spd_inspect.py path\\to\\file.spd      (writes spd_inspect.txt)

Detects plain JSON, ZIP, gzip/zlib, and proprietary SPDBIN (header SPDBIN\\r\\n,
zlib payload typically at offset 0x40)."""
import io, sys, zipfile, zlib, json

def head(b, n=96):
    return "\n".join(f"  {i:04x}  {b[i:i+16].hex(' '):47}  " +
                     "".join(chr(c) if 32 <= c < 127 else "." for c in b[i:i+16])
                     for i in range(0, min(n, len(b)), 16))

def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        raw = f.read()
    out = [f"size: {len(raw)} bytes", "first bytes:", head(raw)]
    if raw[:6] == b"SPDBIN":
        out.append("\nSPDBIN native header detected.")
        for off in (0x40, 8, 16, 32, 64, 80):
            if off >= len(raw):
                continue
            try:
                data = zlib.decompress(raw[off:])
                out.append(f"  zlib OK at offset 0x{off:x} ({off}) -> {len(data)} bytes")
                try:
                    d = json.loads(data.decode("utf-8-sig"))
                    fmt = d.get("format") or (d.get("project") or {}).get("format")
                    out.append(f"  JSON keys: {list(d.keys())[:12]}  format={fmt!r}")
                except Exception as e:
                    out.append(f"  (not JSON: {e})")
                break
            except zlib.error:
                continue
        else:
            out.append("  No zlib payload found at common offsets.")
    if zipfile.is_zipfile(io.BytesIO(raw)):
        out.append("\nZIP archive members:")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for i in z.infolist():
                locked = bool(i.flag_bits & 1)
                out.append(f"- {i.filename}  {i.file_size} bytes" + ("  (password protected)" if locked else ""))
                if not locked and not i.is_dir():
                    with z.open(i) as m:
                        out.append(head(m.read(48), 48))
    text = "\n".join(out)
    print(text)
    with open("spd_inspect.txt", "w", encoding="utf-8") as f:
        f.write(text + "\n")

if __name__ == "__main__":
    main()
