// A downloaded file is only reusable after matching a fresh official release.
const path = require('node:path');
const fs = require('node:fs/promises');
const {createReadStream} = require('node:fs');
const {createHash} = require('node:crypto');
const updates = require('./updates.cjs');

async function cachedFile(directory, asset) {
  const file = path.join(directory, 'mirros-update.download');
  try {
    const stat = await fs.lstat(file);
    if (!stat.isFile() || stat.size !== asset.size) return null;
    const digest = createHash('sha256');
    for await (const chunk of createReadStream(file)) digest.update(chunk);
    return digest.digest('hex') === asset.hash ? file : null;
  } catch { return null; }
}

async function destination({platform, env, packaged, home}) {
  const managed = !packaged && platform === 'linux' && env.MIRROS_DESKTOP_LAUNCHER === '1';
  const target = managed ? path.join(home, '.local/opt/mirros/MirrOS.AppImage')
    : packaged && updates.portableTarget(platform, env);
  if (!target) return null;
  try {
    if (managed) {
      await fs.mkdir(path.dirname(target), {recursive:true});
      try { await fs.lstat(target); return null; }
      catch (error) { if (error.code !== 'ENOENT') return null; }
    }
    await fs.access(path.dirname(target), fs.constants.W_OK);
    if (!managed) {
      if (!(await fs.lstat(target)).isFile()) return null;
      await fs.access(target, fs.constants.W_OK);
    }
    return {target, managed};
  } catch { return null; }
}

function createUpdateManager({version, directory, home, packaged, publish, recording, quit, openRelease,
  platform = process.platform, env = process.env, api = updates}) {
  let busy = false, asset, plan, install;
  const send = (phase, details = {}) => publish({update:{phase, version:asset?.version, managed:!!plan?.managed, ...details}});
  async function run(task) {
    if (busy) return;
    busy = true;
    try { await task(); }
    catch (error) { send('error', {message:error.message}); }
    finally { busy = false; }
  }
  async function ready(download) {
    install = await api.prepareInstaller({...plan, platform, directory, download, hash:asset.hash});
    send('lista');
  }
  return {
    check: () => run(async () => {
      if (install) return;
      asset = plan = null;
      send('comprobando', {message:'Checking GitHub…'});
      const {asset:next, ...status} = await api.checkUpdates({version, platform});
      if (!next) return publish({update:status});
      asset = next;
      plan = await destination({platform, env, packaged, home});
      if (!plan) return send('manual');
      const file = await cachedFile(directory, asset);
      if (file) return ready(file);
      send('disponible', status);
    }),
    download: () => run(async () => {
      if (!plan || !asset || install) return;
      const onProgress = progress => send('descargando', {progress, message:'Downloading update…'});
      onProgress(0);
      await ready(await api.downloadUpdate(asset, directory, {onProgress}));
    }),
    install: () => run(async () => {
      if (!install || recording()) return;
      send('instalando');
      try { await install(); }
      catch (error) { install = null; throw error; }
      install = null;
      plan = null;
      quit();
    }),
    releases: () => run(openRelease),
  };
}
module.exports = {createUpdateManager, cachedFile, destination};
