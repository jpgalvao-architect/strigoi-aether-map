// SPDX-License-Identifier: GPL-3.0-only
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

internal sealed class InstallPayload
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool MoveFileEx(string source, string destination, int flags);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateDirectory(string path, IntPtr securityAttributes);

    private const string Owner = "Azphelumbra installer transaction 1";
    private const string Manifest = "azphelumbra-payload.sha256";
    private readonly string destination, work, stage, backup, plan, log;
    private string step = "initialize";
    private string item = "";

    private InstallPayload(string target, string log)
    {
        string localPath = Path.GetFullPath(target).TrimEnd(Path.DirectorySeparatorChar);
        if (localPath.Length <= Path.GetPathRoot(target).Length ||
            localPath.StartsWith(@"\\", StringComparison.Ordinal) ||
            new DriveInfo(Path.GetPathRoot(localPath)).DriveType == DriveType.Network)
            throw new IOException("Choose a directory on a local Windows drive.");
        destination = @"\\?\" + localPath;
        work = destination + ".azphelumbra-update";
        stage = Path.Combine(work, "stage");
        backup = Path.Combine(work, "backup");
        plan = Path.Combine(work, "pending");
        this.log = log;
    }

    private static int Main(string[] args)
    {
        // The Qt/Python license tree can exceed MAX_PATH under a custom install path.
        AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling", false);
        AppContext.SetSwitch("Switch.System.IO.BlockLongPaths", false);
        try
        {
            if (args.Length == 2 && args[0] == "check")
                return CheckRunning(args[1]);
            if (args.Length == 5 && args[0] == "seed")
                return Seed(args[1], args[2], args[3], args[4]);
            if (args.Length != 5 || args[0] != "install")
                throw new ArgumentException("Invalid installer helper invocation.");
            return new InstallPayload(args[1], args[4]).Run(args[2], args[3]);
        }
        catch (Exception error)
        {
            string message = Describe("initialize", "", error);
            Console.WriteLine(message);
            if (args.Length > 0)
                TryLog(args[args.Length - 1], message);
            return 12;
        }
    }

    private static int CheckRunning(string log)
    {
        var running = new List<string>();
        foreach (string name in new[] { "StrigoiAetherMap", "Azphelumbra", "strigoi-combat", "sonar-capture" })
        {
            foreach (Process process in Process.GetProcessesByName(name))
            {
                using (process)
                {
                    // The standalone capture helpers may belong to other tools.
                    if ((name == "strigoi-combat" || name == "sonar-capture") &&
                        !IsAzphelumbraCapture(process))
                        continue;
                    running.Add(name + ".exe (PID " + process.Id + ")");
                }
            }
        }
        if (running.Count == 0)
            return 0;
        string message = "running: " + string.Join(", ", running);
        Console.WriteLine(message);
        TryLog(log, message);
        return 10;
    }

    private static bool IsAzphelumbraCapture(Process process)
    {
        try
        {
            string module = process.MainModule.FileName;
            return module.IndexOf(@"\_internal\app\assets\", StringComparison.OrdinalIgnoreCase) >= 0;
        }
        catch (Win32Exception) { return false; }
        catch (InvalidOperationException) { return false; }
    }

    private int Run(string bundle, string uninstaller)
    {
        string mutexName = @"Global\Azphelumbra.Setup." +
            Sha256(new MemoryStream(Encoding.UTF8.GetBytes(destination.ToUpperInvariant())));
        using (var mutex = new Mutex(false, mutexName))
        {
            try
            {
                if (!mutex.WaitOne(0))
                {
                    Console.WriteLine("concurrent: " + destination);
                    WriteLog("concurrent: " + destination);
                    return 14;
                }
            }
            catch (AbandonedMutexException) { /* Recover the on-disk transaction below. */ }
            try { return Install(bundle, uninstaller); }
            finally { mutex.ReleaseMutex(); }
        }
    }

    private int Install(string bundle, string uninstaller)
    {
        bool ownsWork = false;
        try
        {
            int running = CheckRunning(log);
            if (running != 0)
                return running;
            WriteLog("begin: " + destination);
            step = "prepare";
            item = work;
            EnsureSafeTree(destination);
            Directory.CreateDirectory(Path.GetDirectoryName(destination));
            if (PlainPathExists(work))
            {
                item = Path.Combine(work, "owner");
                if (!PlainPathExists(item) || File.ReadAllText(item) != Owner)
                    throw new IOException("The adjacent update directory is already in use.");
                ownsWork = true;
                FinishWork();
            }
            item = work;
            if (!CreateDirectory(work, IntPtr.Zero))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            ownsWork = true;
            File.WriteAllText(Path.Combine(work, "owner"), Owner);
            Directory.CreateDirectory(stage);

            step = "extract";
            WriteLog("stage: " + stage);
            Dictionary<string, string> hashes = Extract(bundle);
            item = "Uninstall.exe";
            File.Copy(uninstaller, Path.Combine(stage, item));
            using (var stream = File.OpenRead(uninstaller))
                hashes.Add(item, Sha256(stream));
            item = ".strigoi-install-owned";
            File.WriteAllText(Path.Combine(stage, item), "StrigoiAetherMap");
            using (var stream = File.OpenRead(Path.Combine(stage, item)))
                hashes.Add(item, Sha256(stream));
            WriteLog("staged: " + hashes.Count + " files");

            running = CheckRunning(log);
            if (running != 0)
            {
                TryCleanup();
                return running;
            }
            var paths = new List<string>(hashes.Keys);
            paths.Sort(StringComparer.OrdinalIgnoreCase);
            const string launcher = "StrigoiAetherMap.exe";
            paths.Remove(launcher);
            paths.Insert(0, launcher);
            var existing = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            step = "preflight";
            foreach (string path in paths)
            {
                item = path;
                string target = Path.Combine(destination, path);
                if (EnsureSafeTree(target))
                {
                    using (File.Open(target, FileMode.Open, FileAccess.Write, FileShare.ReadWrite | FileShare.Delete)) { }
                    existing.Add(path);
                }
            }

            step = "promote";
            item = plan;
            string draft = Path.Combine(work, "plan.tmp");
            using (var stream = new FileStream(draft, FileMode.CreateNew, FileAccess.Write))
            {
                using (var writer = new StreamWriter(stream, new UTF8Encoding(false), 1024, true))
                    foreach (string path in paths)
                        writer.WriteLine((existing.Contains(path) ? "1\t" : "0\t") + path);
                stream.Flush(true);
            }
            Move(draft, plan);
            // Prevent shortcut launches during promotion. Rollback also restores the launcher last.
            item = launcher;
            if (existing.Contains(launcher))
                Move(Path.Combine(destination, launcher), Path.Combine(backup, launcher));
            foreach (string path in paths)
            {
                if (path == launcher)
                    continue;
                item = path;
                string target = Path.Combine(destination, path);
                if (existing.Contains(path))
                    Move(target, Path.Combine(backup, path));
                Move(Path.Combine(stage, path), target);
            }
            item = launcher;
            Move(Path.Combine(stage, launcher), Path.Combine(destination, launcher));
            step = "verify";
            foreach (string path in paths)
            {
                item = path;
                Verify(Path.Combine(destination, path), hashes[path]);
            }
            Move(plan, Path.Combine(work, "complete"));
            WriteLog("committed: " + paths.Count + " verified files");
            TryCleanup();
            return 0;
        }
        catch (Exception error)
        {
            string message = Describe(step, item, error);
            Console.WriteLine(message);
            WriteLog(message);
            if (ownsWork)
            {
                try { FinishWork(); }
                catch (Exception recovery)
                {
                    message = Describe("recovery", work, recovery);
                    Console.WriteLine(message);
                    WriteLog(message);
                    return 13;
                }
            }
            return error is InvalidDataException ? 11 : 12;
        }
    }

    private Dictionary<string, string> Extract(string bundle)
    {
        using (var archive = ZipFile.OpenRead(bundle))
        {
            var hashes = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            var entries = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            ZipArchiveEntry manifest = archive.GetEntry(Manifest);
            if (manifest == null)
                throw new InvalidDataException("Missing SHA-256 manifest.");
            using (var reader = new StreamReader(manifest.Open()))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    if (line.Length < 66 || line[64] != '\t')
                        throw new InvalidDataException("Invalid SHA-256 manifest.");
                    hashes.Add(RelativePath(line.Substring(65)), line.Substring(0, 64));
                }
            }
            if (!hashes.ContainsKey("StrigoiAetherMap.exe"))
                throw new InvalidDataException("Missing application launcher.");
            foreach (ZipArchiveEntry entry in archive.Entries)
            {
                if (entry == manifest)
                    continue;
                item = RelativePath(entry.FullName);
                string digest;
                if (!hashes.TryGetValue(item, out digest) || !entries.Add(item))
                    throw new InvalidDataException("Unexpected or duplicate entry.");
                string path = Path.Combine(stage, item);
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (var input = entry.Open())
                using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
                    input.CopyTo(output);
                Verify(path, digest);
            }
            if (entries.Count != hashes.Count)
                throw new InvalidDataException("The archive is missing payload files.");
            return hashes;
        }
    }

    private void FinishWork()
    {
        if (PlainPathExists(plan))
        {
            WriteLog("rollback: " + work);
            string[] paths = File.ReadAllLines(plan);
            Array.Reverse(paths);
            foreach (string row in paths)
            {
                if (!(row.StartsWith("1\t", StringComparison.Ordinal) || row.StartsWith("0\t", StringComparison.Ordinal)))
                    throw new InvalidDataException("Invalid rollback journal.");
                string relative = RelativePath(row.Substring(2));
                string old = Path.Combine(backup, relative);
                string staged = Path.Combine(stage, relative);
                string target = Path.Combine(destination, relative);
                bool hasOld = EnsureSafeTree(old);
                bool hasStaged = EnsureSafeTree(staged);
                bool hasTarget = EnsureSafeTree(target);
                if ((hasOld || row[0] == '0') && hasTarget && !hasStaged)
                    Move(target, staged);
                if (hasOld)
                    Move(old, target);
            }
            Move(plan, Path.Combine(work, "complete"));
            WriteLog("rollback complete");
        }
        TryCleanup();
    }

    private void TryCleanup()
    {
        try
        {
            foreach (string path in Directory.GetFileSystemEntries(work))
                if (Path.GetFileName(path) != "owner")
                    DeleteGenerated(path);
            File.Delete(Path.Combine(work, "owner"));
            Directory.Delete(work);
        }
        catch (Exception error)
        {
            WriteLog(Describe("cleanup", work, error));
        }
    }

    private static void DeleteGenerated(string path)
    {
        FileAttributes attributes = File.GetAttributes(path);
        if ((attributes & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Unexpected reparse point: " + path);
        if ((attributes & FileAttributes.Directory) == 0)
        {
            File.Delete(path);
            return;
        }
        foreach (string child in Directory.GetFileSystemEntries(path))
            DeleteGenerated(child);
        Directory.Delete(path);
    }

    private static bool EnsureSafeTree(string path)
    {
        bool exists = PlainPathExists(path);
        for (string parent = Path.GetDirectoryName(path); parent != null; parent = Path.GetDirectoryName(parent))
            PlainPathExists(parent);
        return exists;
    }

    private static bool PlainPathExists(string path)
    {
        try
        {
            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Unexpected reparse point: " + path);
            return true;
        }
        catch (FileNotFoundException) { return false; }
        catch (DirectoryNotFoundException) { return false; }
    }

    private static string RelativePath(string value)
    {
        string path = value.Replace('/', '\\');
        foreach (string part in path.Split('\\'))
            if (part.Length == 0 || part.EndsWith(".") || part.EndsWith(" ") ||
                part.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                throw new InvalidDataException("Invalid payload path: " + value);
        return path;
    }

    private static void Move(string source, string target)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(target));
        if (!MoveFileEx(source, target, 8)) // MOVEFILE_WRITE_THROUGH
            throw new Win32Exception(Marshal.GetLastWin32Error(), source + " -> " + target);
    }

    private static void Verify(string path, string digest)
    {
        using (var stream = File.OpenRead(path))
            if (!string.Equals(Sha256(stream), digest, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("SHA-256 mismatch.");
    }

    private static string Sha256(Stream stream)
    {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
    }

    private static int Seed(string data, string language, string digest, string log)
    {
        string path = Path.Combine(data, "installation.json");
        try
        {
            Directory.CreateDirectory(data);
            using (var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
            using (var writer = new StreamWriter(stream))
                writer.Write("{\"default_language\":\"" + language +
                    "\",\"terms_version\":\"1.2\",\"terms_sha256\":\"" + digest + "\"}");
            return 0;
        }
        catch (IOException error)
        {
            if ((error.HResult & 0xffff) == 80 || (error.HResult & 0xffff) == 183)
                return 0;
            throw;
        }
    }

    private static string Describe(string step, string file, Exception error)
    {
        var native = error as Win32Exception;
        int code = native != null ? native.NativeErrorCode :
            ((uint)error.HResult >> 16) == 0x8007 ? error.HResult & 0xffff : 0;
        string win32 = code == 0 ? "" : ", Win32=" + code + " (" + new Win32Exception(code).Message + ")";
        return step + ": " + file + " [HRESULT=0x" + error.HResult.ToString("X8") + win32 + "] " + error.Message;
    }

    private void WriteLog(string message) { TryLog(log, message); }

    private static void TryLog(string path, string message)
    {
        try { File.AppendAllText(path, DateTimeOffset.Now.ToString("o") + " " + message + Environment.NewLine); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}
