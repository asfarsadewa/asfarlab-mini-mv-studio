// The master is the only clock for notes, marks and the timeline.
// The staging clip has neither a prologue nor an end card.
async function loadScreening() {
  const response = await fetch(base + 'build/screening.json');
  if (!response.ok) return;
  const report = await response.json();
  const built = Date.parse(response.headers.get('Last-Modified'));
  const inputs = await Promise.all(['film.py','brief.json','build/staging.mp4'].map(
    file => fetch(base + file, {method:'HEAD'})));
  const {start, end} = brief.full;
  if (inputs.some(r => !r.ok || Date.parse(r.headers.get('Last-Modified')) > built) ||
      report.take !== brief.take || report.fps !== FPS ||
      report.full.start !== start || report.full.end !== end) {
    $('meta').textContent = 'The staging pass is out of date. Run screen.py again.';
    return;
  }

  const master = v.src, description = $('meta').textContent;
  let silent;
  function switchSource() {
    return sourceChange ??= replaceSource().finally(() => { sourceChange = null; });
  }
  async function replaceSource() {
    const button = $('staging');
    button.disabled = true;
    const resume = !v.paused, rate = v.playbackRate;
    const at = filmTime();
    v.pause();
    try {
      if (!silent) {
        const r = await fetch(base + 'build/staging.mp4');
        if (!r.ok) throw Error('Run screen.py to rebuild the staging pass.');
        silent = URL.createObjectURL(await r.blob());
      }
      staging = !staging;
      v.src = staging ? silent : master;
      v.playbackRate = rate;
      seek(staging ? Math.min(at, prologue + report.frames / FPS - 1 / FPS) : at);
      button.classList.toggle('on', staging);
      button.setAttribute('aria-pressed', String(staging));
      button.textContent = staging ? 'Back to master' : 'Staging only';
      $('meta').textContent = staging ? 'Silent staging · Song only · Notes use film time' : description;
      if (resume) await v.play();
    } catch (e) {
      $('meta').textContent = e.message;
    } finally {
      button.disabled = false;
    }
  }
  $('staging').onclick = switchSource;
  $('staging').hidden = false;
  $('screening').hidden = false;
  const {findings, music} = report;
  $('screenSummary').textContent = 'Screening · ' + findings.length + ' to check';
  const inSong = t => Number.isFinite(t) && t >= start && t < end;
  const cues = [];
  for (const part of music.sections) {
    if (!inSong(part.word)) continue;
    const beat = inSong(part.beat) ? ' · beat ' + fmt(songTimeToFilm(part.beat)) : '';
    cues.push({t: songTimeToFilm(part.word), label: part.name + beat, chorus: part.chorus});
  }
  if (inSong(music.rise)) cues.push({t: songTimeToFilm(music.rise), label: 'Strongest rise in volume'});
  if (brief.hit > 0 && inSong(brief.hit)) cues.push({t: songTimeToFilm(brief.hit), label: 'Director’s cue'});
  cues.sort((a,b) => a.t - b.t);
  const picture = findings.map(item => {
    const labels = {
      hidden: item.clip + ' · No visible change for ' + item.frames + ' frames',
      covered: item.clip + ' · Later layers changed all pixels for ' + item.frames + ' frames',
      title: 'Opening title · Low contrast on ' + item.percent + '% of the text pixels',
      caption: 'Fast caption · ' + item.seconds + ' s · ' + item.text
    };
    return {...item, t: item.t + prologue, label: labels[item.kind]};
  });

  for (const cue of cues.filter(c => c.chorus)) {
    const mark = document.createElement('span');
    mark.className = 'cue';
    mark.style.left = 100 * cue.t / masterDuration + '%';
    $('tl').appendChild(mark);
  }
  function list(isMusic) {
    const items = isMusic ? cues : picture;
    $('musicTab').classList.toggle('on', isMusic);
    $('findingsTab').classList.toggle('on', !isMusic);
    const checks = ['Check each mark in the master. A fade can hide a person on purpose.'];
    if (!report.draws) checks.push('No standard sprites to check.');
    if (!report.standardTitle) checks.push('Check custom titles by eye.');
    $('screenHelp').textContent = isMusic ?
      ['Times include the prologue. Select a cue to hear the lead-in. Blue marks show chorus entries.',
        ...music.warnings].join(' ') :
      checks.join(' ');
    const buttons = items.map(item => {
      const button = document.createElement('button');
      const clock = document.createElement('time');
      clock.textContent = fmt(item.t);
      const text = document.createElement('span');
      text.textContent = item.label;
      if (item.kind === 'hidden') text.className = 'flag';
      button.append(clock, text);
      button.onclick = async () => {
        if (sourceChange) await sourceChange;
        v.pause();
        if (staging && (isMusic || item.kind === 'title' || item.kind === 'caption')) await switchSource();
        held = Number.isFinite(item.x);
        lensAt = held ? {x:item.x, y:item.y} : null;
        setRate(isMusic ? 1 : 0.5);
        seek(isMusic ? Math.max(prologue, item.t - 2) : item.t + (item.frames ? 0.5 * item.frames / FPS : 0));
        if (isMusic) v.play();
      };
      return button;
    });
    $('screenList').replaceChildren(...buttons);
    if (!items.length) $('screenList').textContent = isMusic ? 'No timed cues.' : 'No automatic flags.';
  }
  $('findingsTab').onclick = () => list(false);
  $('musicTab').onclick = () => list(true);
  list(false);
  if (new URLSearchParams(location.search).has('screen')) $('screening').open = true;

  const map = await fetch(base + 'build/music_map.json', {method:'HEAD'});
  if (map.ok) {
    $('listen').hidden = false;
    $('listen').href = 'listen.html?film=' + encodeURIComponent(film);
  }
}
