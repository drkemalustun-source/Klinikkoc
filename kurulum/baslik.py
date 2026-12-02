"""Windows: KlinikKoç penceresinin başlık çubuğu, "Yardım" menüsü başlığın yanında olacak biçimde.

Windows başlık çubuğuna menü koymaya izin vermez. Bu yüzden sistemin başlık çubuğu kaldırılır (pencere kenarları ve
gölgesi kalır), pywebview'in menü şeridi başlık çubuğu olur: solda simge + "KlinikKoç" + menüler, sağda küçült /
büyüt / kapat. Şeridin boş yerinden sürüklenir (ekran kenarına yapıştırma da çalışır), çift tıklayınca büyür;
yanlardan ve alttan boyutlandırılır. Bir şey ters giderse pencere sistemin başlık çubuğuyla açık kalır.

pencere.py, pencere göründükten sonra kur(w) çağırır. Yalnız Python'un kendi kitaplığı ve pywebview'in yüklediği
.NET (pythonnet) kullanılır.
"""
import ctypes
import ctypes.wintypes as w

_u = ctypes.windll.user32
_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_u.CallWindowProcW.argtypes = [ctypes.c_void_p, w.HWND, w.UINT, w.WPARAM, w.LPARAM]
_u.CallWindowProcW.restype = _LRESULT
_u.SetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_void_p]
_u.SetWindowLongPtrW.restype = ctypes.c_void_p
_u.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
_u.SendMessageW.restype = _LRESULT

WM_NCCALCSIZE, WM_NCLBUTTONDOWN, HTCAPTION = 0x0083, 0x00A1, 2
_SAKLA = []  # geri çağırmalar çöpe gitmesin


class _NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", w.RECT * 3), ("lppos", ctypes.c_void_p)]


def _baslik_cubugunu_kaldir(hwnd):
    """Sistemin başlık çubuğunu kaldırır; yan ve alt kenarlar (boyutlandırma), gölge ve ekrana yapıştırma kalır."""
    eski = _u.GetWindowLongPtrW(hwnd, -4) if hasattr(_u, "GetWindowLongPtrW") else None

    def proc(h, msg, wp, lp):
        if msg == WM_NCCALCSIZE and wp:
            p = ctypes.cast(lp, ctypes.POINTER(_NCCALCSIZE_PARAMS)).contents
            ust, sol = p.rgrc[0].top, p.rgrc[0].left
            sonuc = _u.CallWindowProcW(eski, h, msg, wp, lp)
            kenar = p.rgrc[0].left - sol
            # Büyütülmüşken pencere ekranın kenar kalınlığı kadar dışarı taşar: üstte de o kadar boşluk bırakılır.
            p.rgrc[0].top = ust + (kenar if _u.IsZoomed(h) else 0)
            return sonuc
        return _u.CallWindowProcW(eski, h, msg, wp, lp)

    _u.GetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int]
    _u.GetWindowLongPtrW.restype = ctypes.c_void_p
    eski = _u.GetWindowLongPtrW(hwnd, -4)
    yeni = _WNDPROC(proc)
    _SAKLA.append(yeni)
    _u.SetWindowLongPtrW(hwnd, -4, ctypes.cast(yeni, ctypes.c_void_p))
    _u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)  # SWP_FRAMECHANGED


def kur(pencere):
    """pywebview penceresinin menü şeridini başlık çubuğuna çevirir (pencere göründükten sonra çağrılır)."""
    import clr  # noqa: F401  (pywebview zaten yükler)
    from System import Action, EventHandler
    from System.Drawing import Font, FontStyle, Size
    from System.Windows.Forms import (FormWindowState, MouseButtons, MouseEventHandler, Padding, ToolStripButton,
                                      ToolStripItemAlignment, ToolStripLabel, ToolStripItemDisplayStyle,
                                      ToolStripItemImageScaling)

    form = pencere.native
    seritler = [c for c in form.Controls if "MenuStrip" in str(c.GetType())]
    if not seritler:
        return False
    serit = seritler[0]

    def yap():
        olcek = form.DeviceDpi / 96.0 if hasattr(form, "DeviceDpi") else 1.0
        yukseklik = int(32 * olcek)
        serit.AutoSize = False
        serit.Height = yukseklik

        # Solda: simge ve "KlinikKoç"
        ad = ToolStripLabel(form.Text)
        try:
            ad.Image = form.Icon.ToBitmap()
            ad.ImageScaling = ToolStripItemImageScaling.SizeToFit
            ad.DisplayStyle = ToolStripItemDisplayStyle.ImageAndText
        except Exception:
            pass
        ad.Font = Font(serit.Font.FontFamily, serit.Font.Size, FontStyle.Regular)
        ad.Margin = Padding(int(6 * olcek), 0, int(10 * olcek), 0)
        serit.Items.Insert(0, ad)

        # Sağda: küçült, büyüt/eski boyut, kapat (Windows'un kendi simge yazı tipi)
        simge = Font("Segoe MDL2 Assets", 7.5)

        def dugme(yazi, is_):
            b = ToolStripButton(yazi)
            b.Alignment = ToolStripItemAlignment.Right
            b.AutoSize = False
            b.Size = Size(int(46 * olcek), yukseklik)
            b.Font = simge
            b.Click += EventHandler(lambda s, e: is_())
            return b

        def kapat():
            form.Close()

        def kucult():
            form.WindowState = FormWindowState.Minimized

        def buyut():
            form.WindowState = (FormWindowState.Normal if form.WindowState == FormWindowState.Maximized
                                else FormWindowState.Maximized)

        b_kapat, b_buyut, b_kucult = dugme("", kapat), dugme("", buyut), dugme("", kucult)
        for b in (b_kapat, b_buyut, b_kucult):  # sağa hizalananlar sağdan sola dizilir
            serit.Items.Add(b)

        def boyut_degisti(s, e):
            b_buyut.Text = "" if form.WindowState == FormWindowState.Maximized else ""
        form.Resize += EventHandler(boyut_degisti)

        # Şeridin boş yeri başlık çubuğu gibi: sürükle, çift tıkla büyüt
        def fare(s, e):
            if e.Button != MouseButtons.Left:
                return
            oge = serit.GetItemAt(e.Location)
            if oge is not None and oge is not ad:
                return
            if e.Clicks == 2:
                buyut()
                return
            _u.ReleaseCapture()
            _u.SendMessageW(form.Handle.ToInt64(), WM_NCLBUTTONDOWN, HTCAPTION, 0)
        serit.MouseDown += MouseEventHandler(fare)

        _baslik_cubugunu_kaldir(form.Handle.ToInt64())

    form.Invoke(Action(yap))
    return True
