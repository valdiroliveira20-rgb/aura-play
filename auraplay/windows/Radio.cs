// Radio AD Pombal no computador: abre a pagina da propria radio em janela limpa, na frente
// do Aura Play (que fica em tela cheia), e devolve a tela a ele quando a janela fecha.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

[assembly: AssemblyTitle("Rádio AD Pombal")]
[assembly: AssemblyProduct("Aura Play")]

static class Radio
{
    const string Endereco = "https://adpombal.com.br/radio";

    delegate bool PorJanela(IntPtr janela, IntPtr dado);
    [DllImport("user32.dll")] static extern bool EnumWindows(PorJanela f, IntPtr dado);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr j);
    [DllImport("user32.dll")] static extern bool IsWindow(IntPtr j);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr j);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr j);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr j, int modo);
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int processo);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr j, IntPtr p);
    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool juntar);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr j, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr j, StringBuilder s, int n);

    static HashSet<IntPtr> Janelas(bool soRadio)
    {
        var achadas = new HashSet<IntPtr>();
        EnumWindows((j, _) =>
        {
            var s = new StringBuilder(256);
            GetClassName(j, s, 256);
            if (s.ToString() != "Chrome_WidgetWin_1" || !IsWindowVisible(j)) return true;
            GetWindowText(j, s, 256);
            if (!soRadio || s.ToString().Contains("AD Pombal") || s.ToString().Contains("adpombal")) achadas.Add(j);
            return true;
        }, IntPtr.Zero);
        return achadas;
    }

    static void Frente(IntPtr j)
    {
        uint eu = GetCurrentThreadId(), outro = GetWindowThreadProcessId(GetForegroundWindow(), IntPtr.Zero);
        bool junto = outro != 0 && outro != eu && AttachThreadInput(eu, outro, true);
        SetForegroundWindow(j);
        if (junto) AttachThreadInput(eu, outro, false);
    }

    [STAThread]
    static void Main()
    {
        IntPtr aura = IntPtr.Zero;
        foreach (var p in Process.GetProcessesByName("AuraPlay"))
            if (p.MainWindowHandle != IntPtr.Zero) aura = p.MainWindowHandle;

        var antes = Janelas(false);
        AllowSetForegroundWindow(-1);
        if (!Abrir()) return;

        IntPtr radio = IntPtr.Zero;
        for (int i = 0; i < 100 && radio == IntPtr.Zero; i++)
        {
            Thread.Sleep(200);
            foreach (var j in Janelas(true)) if (!antes.Contains(j)) radio = j;
        }
        if (radio == IntPtr.Zero) return;
        for (int i = 0; i < 10 && GetForegroundWindow() != radio; i++)
        {
            Frente(radio);
            Thread.Sleep(200);
        }
        while (IsWindow(radio)) Thread.Sleep(400);
        if (aura != IntPtr.Zero && IsWindow(aura))
        {
            if (IsIconic(aura)) ShowWindow(aura, 9);
            Frente(aura);
        }
    }

    static bool Abrir()
    {
        foreach (var raiz in new[] { Environment.SpecialFolder.ProgramFilesX86, Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.LocalApplicationData })
            foreach (var nome in new[] { @"Microsoft\Edge\Application\msedge.exe", @"Google\Chrome\Application\chrome.exe" })
            {
                var exe = Path.Combine(Environment.GetFolderPath(raiz), nome);
                if (!File.Exists(exe)) continue;
                Process.Start(new ProcessStartInfo(exe, "--app=" + Endereco + " --start-maximized") { UseShellExecute = false });
                return true;
            }
        Process.Start(new ProcessStartInfo(Endereco) { UseShellExecute = true });
        return false;
    }
}
