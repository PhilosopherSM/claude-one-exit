// Only initialize an unset preference while Desktop is stopped.
const fs = require('node:fs');
const path = require('node:path');
const directory = path.join(process.env.HOME, '.config', 'Claude');
const file = path.join(directory, 'claude_desktop_config.json');
for (const pid of fs.readdirSync('/proc').filter(name => /^\d+$/.test(name))) {
    try {
        if (fs.readFileSync('/proc/' + pid + '/comm', 'utf8').trim() === 'claude-desktop') process.exit(0);
    } catch (error) {
        if (error.code !== 'ENOENT') throw error;
    }
}
fs.mkdirSync(directory, {recursive:true, mode:0o700});
const original = fs.existsSync(file) ? fs.readFileSync(file,'utf8') : null;
const config = original === null ? {} : JSON.parse(original);
config.preferences ??= {};
if (typeof config.preferences !== 'object' || Array.isArray(config.preferences)) throw Error('Invalid Claude preferences');
if ('menuBarEnabled' in config.preferences) process.exit(0);
config.preferences.menuBarEnabled = false;
const temp = file + '.tmp-' + process.pid;
fs.writeFileSync(temp, JSON.stringify(config,null,2), {flag:'wx', mode:0o600});
try {
    if (original === null) fs.linkSync(temp,file);
    else if (fs.readFileSync(file,'utf8') === original) fs.renameSync(temp,file);
} finally {
    if (fs.existsSync(temp)) fs.unlinkSync(temp);
}
