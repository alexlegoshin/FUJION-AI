// Заставка загрузки ЦУП FUJION (08.10, идея Алексея): баннер на половину площади экрана по центру, ПОЗАДИ всех окон
// (сразу над рабочим столом), внизу мелким белым шрифтом — стадия загрузки и секундомер.
// Запуск — FUJION_CUP.vbs ДО PowerShell (exe стартует за доли секунды). Стадии пишут FUJION_CUP.ps1 и start.sh в
// C:\Users\Public\fujion-cup\stage.txt; строка "__close__" — плавно закрыться. Предохранитель — 4 мин.
// Сборка: build.cmd рядом (csc из .NET Framework 4.x, без установки чего-либо).
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

class Splash : Form
{
    const string StageFile = @"C:\Users\Public\fujion-cup\stage.txt";
    static readonly string Banner = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "cup_banner.png");
    const int MaxSeconds = 240;

    readonly DateTime t0 = DateTime.Now;
    readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer();
    Bitmap img;
    string stage = "запуск";
    DateTime stageSince = DateTime.Now;
    bool closing;
    IntPtr hFont;
    Rectangle textRect;

    [DllImport("user32.dll")] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint cmd);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("gdi32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateFontW(int h, int w, int esc, int ori, int weight,
        uint italic, uint underline, uint strike, uint charset, uint outPrec, uint clipPrec, uint quality, uint pitch, string face);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32.dll")] static extern int SetBkMode(IntPtr dc, int mode);
    [DllImport("gdi32.dll")] static extern uint SetTextColor(IntPtr dc, int color);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int DrawTextW(IntPtr dc, string s, int n, ref RECT r, uint fmt);
    [StructLayout(LayoutKind.Sequential)] struct RECT { public int L, T, R, B; }
    [StructLayout(LayoutKind.Sequential)] struct WINDOWPOS { public IntPtr hwnd, after; public int x, y, cx, cy; public uint flags; }

    const uint SWP_NOSIZE = 1, SWP_NOMOVE = 2, SWP_NOZORDER = 4, SWP_NOACTIVATE = 0x10, GW_HWNDPREV = 3;
    const int WM_WINDOWPOSCHANGING = 0x46, WM_MOUSEACTIVATE = 0x21, MA_NOACTIVATE = 3;

    Splash()
    {
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        BackColor = Color.FromArgb(13, 16, 21);
        DoubleBuffered = true;
        Text = "FUJION — загрузка ЦУП";
        // половина площади основного экрана, пропорции баннера
        Rectangle scr = Screen.PrimaryScreen.Bounds;
        double ar = 2.0;
        try { using (var src = Image.FromFile(Banner)) { ar = (double)src.Width / src.Height; img = Scale(src, scr, out ar); } } catch { }
        int w = img != null ? img.Width : (int)Math.Sqrt(scr.Width * scr.Height / 2.0 * ar);
        int h = img != null ? img.Height : (int)(w / ar);
        Bounds = new Rectangle(scr.X + (scr.Width - w) / 2, scr.Y + (scr.Height - h) / 2, w, h);
        int fh = Math.Max(13, h / 46);                                   // ~15 px на 720 — «маленьким шрифтом»
        hFont = CreateFontW(-fh, 0, 0, 0, 300, 0, 0, 0, 1, 0, 0, 5 /*CLEARTYPE*/, 0, "Stolzl Light");
        textRect = new Rectangle(0, h - fh * 4, w, fh * 2);
        tick.Interval = 100;
        tick.Tick += (s, e) => OnTick();
    }

    static Bitmap Scale(Image src, Rectangle scr, out double ar)
    {
        ar = (double)src.Width / src.Height;
        int w = (int)Math.Round(Math.Sqrt(scr.Width * (double)scr.Height / 2.0 * ar));
        int h = (int)Math.Round(w / ar);
        var b = new Bitmap(w, h);
        using (var g = Graphics.FromImage(b))
        {
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.DrawImage(src, 0, 0, w, h);
        }
        return b;
    }

    protected override bool ShowWithoutActivation { get { return true; } }

    protected override CreateParams CreateParams
    {
        get
        {
            var cp = base.CreateParams;
            cp.ExStyle |= 0x08000000 /*NOACTIVATE*/ | 0x80 /*TOOLWINDOW: нет в Alt-Tab*/;
            return cp;
        }
    }

    // место в стопке окон — сразу над рабочим столом (Progman): позади всех окон, но не под обоями
    IntPtr SlotAboveDesktop()
    {
        IntPtr prog = FindWindow("Progman", null);
        if (prog == IntPtr.Zero) return new IntPtr(1);                  // HWND_BOTTOM
        IntPtr prev = GetWindow(prog, GW_HWNDPREV);
        return prev == Handle ? IntPtr.Zero : prev;                     // Zero — уже на месте
    }

    protected override void WndProc(ref Message m)
    {
        if (m.Msg == WM_MOUSEACTIVATE) { m.Result = (IntPtr)MA_NOACTIVATE; return; }
        if (m.Msg == WM_WINDOWPOSCHANGING && IsHandleCreated)
        {
            var wp = (WINDOWPOS)Marshal.PtrToStructure(m.LParam, typeof(WINDOWPOS));
            if ((wp.flags & SWP_NOZORDER) == 0)
            {
                IntPtr slot = SlotAboveDesktop();
                if (slot != IntPtr.Zero) { wp.after = slot; Marshal.StructureToPtr(wp, m.LParam, false); }
                else { wp.flags |= SWP_NOZORDER; Marshal.StructureToPtr(wp, m.LParam, false); }
            }
        }
        base.WndProc(ref m);
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        IntPtr slot = SlotAboveDesktop();
        if (slot != IntPtr.Zero) SetWindowPos(Handle, slot, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
        tick.Start();
    }

    void OnTick()
    {
        if (closing)
        {
            Opacity = Math.Max(0, Opacity - 0.12);
            if (Opacity <= 0.01) Close();
            return;
        }
        string s = ReadStage();
        if (s != null && s != stage)
        {
            if (s == "__close__") { closing = true; return; }
            stage = s; stageSince = DateTime.Now;
        }
        if ((DateTime.Now - t0).TotalSeconds > MaxSeconds) { closing = true; return; }
        Invalidate(textRect);
    }

    // свежая строка из файла стадий (старше запуска заставки — от прошлого сеанса, не считается)
    string ReadStage()
    {
        try
        {
            var fi = new FileInfo(StageFile);
            if (!fi.Exists || fi.LastWriteTime < t0.AddSeconds(-2)) return null;
            using (var fs = new FileStream(StageFile, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var r = new StreamReader(fs, new UTF8Encoding(false)))
            {
                string t = r.ReadToEnd().Trim();
                if (t.Length == 0) return null;
                int nl = t.LastIndexOf('\n');
                return (nl >= 0 ? t.Substring(nl + 1) : t).Trim();
            }
        }
        catch { return null; }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        if (img != null) e.Graphics.DrawImageUnscaled(img, 0, 0);
        double total = (DateTime.Now - t0).TotalSeconds;
        int dots = (int)((DateTime.Now - stageSince).TotalMilliseconds / 400) % 4;
        string line = stage + new string('.', dots).PadRight(3, '\u2007') + "   ·   " + total.ToString("0.0") + " с";
        IntPtr dc = e.Graphics.GetHdc();
        try
        {
            IntPtr old = SelectObject(dc, hFont);
            SetBkMode(dc, 1);                                            // прозрачный фон текста
            SetTextColor(dc, 0xFFFFFF);
            var r = new RECT { L = textRect.Left, T = textRect.Top, R = textRect.Right, B = textRect.Bottom };
            DrawTextW(dc, line, line.Length, ref r, 0x1 /*CENTER*/ | 0x4 /*VCENTER*/ | 0x20 /*SINGLELINE*/ | 0x800 /*NOPREFIX*/);
            SelectObject(dc, old);
        }
        finally { e.Graphics.ReleaseHdc(dc); }
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        if (hFont != IntPtr.Zero) DeleteObject(hFont);
        base.OnFormClosed(e);
    }

    [STAThread]
    static void Main()
    {
        bool fresh;
        using (new Mutex(true, @"Local\FujionCupSplash", out fresh))
        {
            if (!fresh) return;                                          // одна заставка на сеанс
            Application.EnableVisualStyles();
            Application.Run(new Splash());
        }
    }
}
