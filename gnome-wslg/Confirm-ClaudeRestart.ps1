param([string]$Prompt = 'Restart Claude Desktop only?')
while ($true) {
    [Console]::Write("$Prompt [Y/n] ")
    $answer = [Console]::ReadLine()
    if ($null -eq $answer) { exit 1 }
    switch ($answer.Trim()) {
        ''  { exit 0 }
        'y' { exit 0 }
        'n' { exit 1 }
    }
}
