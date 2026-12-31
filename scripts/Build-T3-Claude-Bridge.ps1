$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$pyScript = Join-Path $repoRoot 'scripts\t3-claude-bridge.py'
if (-not (Test-Path -LiteralPath $pyScript)) {
    throw "Bridge script not found: $pyScript"
}

$pyExe = (Get-Command python.exe -ErrorAction Stop).Source
$csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) {
    throw "Windows C# compiler not found at $csc"
}

$outDir = Join-Path $env:LOCALAPPDATA 'ClaudeOneExit\bin'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
$outExe = Join-Path $outDir 'claude-one-exit-bridge.exe'
$tmpCs = Join-Path $env:TEMP 'claude-one-exit-bridge.cs'

$escapedPy = $pyExe.Replace('\', '\\')
$escapedScript = $pyScript.Replace('\', '\\')

$csSource = @"
using System;
using System.Diagnostics;
using System.Text;

class Program {
    static string QuoteArg(string arg) {
        if (string.IsNullOrEmpty(arg)) return "\"\"";
        bool needsQuotes = false;
        foreach (char c in arg) {
            if (char.IsWhiteSpace(c) || c == '"') { needsQuotes = true; break; }
        }
        if (!needsQuotes) return arg;
        var sb = new StringBuilder();
        sb.Append('"');
        int backslashes = 0;
        foreach (char c in arg) {
            if (c == '\\') {
                backslashes++;
            } else if (c == '"') {
                sb.Append('\\', backslashes * 2 + 1);
                sb.Append('"');
                backslashes = 0;
            } else {
                if (backslashes > 0) { sb.Append('\\', backslashes); backslashes = 0; }
                sb.Append(c);
            }
        }
        if (backslashes > 0) sb.Append('\\', backslashes * 2);
        sb.Append('"');
        return sb.ToString();
    }

    static int Main(string[] args) {
        var psi = new ProcessStartInfo {
            FileName = "$escapedPy",
            UseShellExecute = false,
            CreateNoWindow = false,
            RedirectStandardInput = false,
            RedirectStandardOutput = false,
            RedirectStandardError = false
        };
        var sb = new StringBuilder();
        sb.Append("-u ");
        sb.Append(QuoteArg("$escapedScript"));
        foreach (string a in args) {
            sb.Append(' ');
            sb.Append(QuoteArg(a));
        }
        psi.Arguments = sb.ToString();

        using (var proc = Process.Start(psi)) {
            if (proc == null) return 1;
            Console.CancelKeyPress += (s, e) => {
                e.Cancel = true;
                try { if (!proc.HasExited) proc.Kill(); } catch {}
            };
            proc.WaitForExit();
            return proc.ExitCode;
        }
    }
}
"@

[System.IO.File]::WriteAllText($tmpCs, $csSource, (New-Object System.Text.UTF8Encoding($false)))
& $csc /nologo /optimize+ /target:exe /out:$outExe $tmpCs
if ($LASTEXITCODE -ne 0) { throw "csc compilation failed with exit code $LASTEXITCODE" }
Remove-Item -LiteralPath $tmpCs -Force -ErrorAction SilentlyContinue

Write-Output "BUILT: $outExe"
