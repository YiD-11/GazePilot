using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("眸点")]
[assembly: AssemblyDescription("Windows 视线鼠标")]
[assembly: AssemblyProduct("GazePilot")]
[assembly: AssemblyVersion("0.1.0.0")]

static class Launcher
{
    [STAThread]
    static int Main(string[] args)
    {
        bool check = args.Length == 1 && args[0] == "--check";
        try
        {
            string path = AppDomain.CurrentDomain.BaseDirectory;
            string python = Path.Combine(path, "runtime", "Scripts", "pythonw.exe");
            string script = Path.Combine(path, "app", "main.py");
            if (!File.Exists(script) || !File.Exists(python))
                throw new FileNotFoundException("找不到程序文件。请保留完整的 GazePilot 安装目录。");
            var start = new ProcessStartInfo(python, "-E -s -B \"" + script + "\"" + (check ? " --check" : ""));
            start.WorkingDirectory = Path.GetDirectoryName(script);
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            using (var process = Process.Start(start))
            {
                process.WaitForExit();
                if (!check && process.ExitCode != 0)
                    MessageBox.Show("眸点意外停止。请检查运行环境或重新打开程序。", "眸点");
                return process.ExitCode;
            }
        }
        catch (Exception err)
        {
            if (!check) MessageBox.Show(err.Message, "眸点");
            return 1;
        }
    }
}
