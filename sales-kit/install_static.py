"""Install only Satış Masası on a matching static v12.2.0 document root. No network."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / 'hosting'
TAG = b'  <script src="/satis.js?v=1.0.0" defer></script>\n'
BASE = '7e65fba07224de7cde447c452040909dc06cdf214b3080cc94ab4b202ad86158'
APP = 'b50ef5b9d82b3e45a3346a63afac4acb8cde564f07c2d3aa4dce79249191e11e'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def publish(target, data, previous=None):
    # Stage on the same volume and expose the entry page only after all assets.
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
        name = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            name.unlink(missing_ok=True)
            raise
    try:
        require(name.read_bytes() == data, 'Yazma kontrolü başarısız.')
        if previous is not None:
            require(not target.is_symlink() and target.read_bytes() == previous,
                    'Yayın sırasında ana sayfa değişti. İşlem durdu.')
            name.chmod(stat.S_IMODE(target.stat().st_mode) & 0o777)
            os.replace(name, target)
        else:
            name.chmod(0o644)
            os.link(name, target)  # Never clobber a different existing asset.
    finally:
        name.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--apply', action='store_true')
    action.add_argument('--undo', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    require(root != ASSETS.resolve(), 'Hedef ayrı bir statik yayın dizini olmalı.')
    index = root / 'index.html'
    require(index.is_file() and not index.is_symlink(), 'index.html bulunamadı veya bağlantı.')
    page = index.read_bytes()
    installed = page.count(TAG)
    original = page.replace(TAG, b'')
    require(installed <= 1 and digest(original) == BASE and digest((root / 'app.js').read_bytes()) == APP,
            'Sürüm veya içerik değişmiş. Otomatik işlem yapılmadı.')
    print('Haritalar 12.2.0 ·', 'Etkin' if installed else 'Modül kapalı')
    if args.undo:
        if installed:
            publish(index, original, page)
        print('Giriş sayfası önceki sürümde. Veri dosyalarına dokunulmadı.')
        return
    bundle = (ASSETS / 'satis.js').read_bytes()
    files = {}
    for file, sha, count, size in json.loads((HERE / 'manifest.json').read_text()):
        require(re.fullmatch(r'satis-[0-9a-f]{12}\.json\.gz', file), 'Geçersiz dosya adı.')
        data = (ASSETS / file).read_bytes()
        require(digest(data) == sha and len(data) == size and sha.encode() in bundle,
                'Paket veya betik uyuşmuyor.')
        files[file] = data
    files['satis.js'] = bundle
    output = (ASSETS / 'index.html').read_bytes()
    require(output.count(TAG) == 1 and output.replace(TAG, b'') == original, 'Paketin ana sayfası farklı.')
    pending = []
    for name, data in files.items():
        dst = root / name
        require(not dst.is_symlink(), 'Bağlantı hedefi reddedildi.')
        if dst.exists():
            require(dst.read_bytes() == data, 'Farklı sürüm zaten var. Üzerine yazılmadı. ' + name)
        else:
            pending.append((dst, data))
    print(len(pending), 'eksik modül dosyası.')
    if not args.apply:
        print('Kontrol tamamlandı. Değişiklik yapılmadı.')
        return
    for dst, data in pending:
        publish(dst, data)
    if not installed:
        publish(index, output, page)
    require(index.read_bytes() == output, 'Son kontrol başarısız.')
    print('Satış Masası dosyaları kuruldu. Tarayıcıdan kaynak sayısını kontrol edin.')


if __name__ == '__main__':
    main()
