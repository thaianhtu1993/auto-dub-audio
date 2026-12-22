using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class Launcher {
    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                   "AutoThuyetMinh", "Data");
        try {
            Directory.CreateDirectory(data);
            var info = new ProcessStartInfo(Path.Combine(root, "runtime", "python.exe"),
                                            "-E -s -X utf8 -m backend.desktop");
            info.WorkingDirectory = root;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.RedirectStandardError = true;
            info.RedirectStandardOutput = true;
            using (var child = Process.Start(info)) {
                child.BeginOutputReadLine();
                string errors = child.StandardError.ReadToEnd();
                child.WaitForExit();
                if (errors.Length > 0) File.WriteAllText(Path.Combine(data, "launcher.log"), errors);
                if (child.ExitCode != 0 && errors.Length > 0)
                    MessageBox.Show("The studio stopped. Check the log in " + data, "Auto Thuyết Minh");
            }
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, "Auto Thuyết Minh");
        }
    }
}
