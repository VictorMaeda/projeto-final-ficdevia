// O arquivo só sai do navegador junto com os outros anexos do formulário.
const formats = [
  ['audio/webm;codecs=opus', 'webm'],
  ['audio/webm', 'webm'],
  ['audio/mp4', 'm4a'],
  ['audio/ogg;codecs=opus', 'ogg'],
  ['audio/ogg', 'ogg'],
];

function stopTracks(stream) {
  stream?.getTracks().forEach(track => track.stop());
}

function microphoneError(error) {
  switch (error.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return 'Permita o uso do microfone nas configurações do navegador e tente novamente.';
    case 'NotFoundError':
      return 'Nenhum microfone encontrado. Conecte um microfone ou escolha um arquivo.';
    case 'NotReadableError':
      return 'O microfone está indisponível. Feche outros aplicativos que possam estar usando o dispositivo.';
    default:
      return 'Não foi possível gravar. Tente novamente ou escolha um arquivo de áudio.';
  }
}

export function setupRecorder({ input, icon, upload, hasSpace, attach, signal }) {
  if (input.disabled) return;
  const form = input.form;
  const format = formats.find(([type, ext]) =>
    window.MediaRecorder?.isTypeSupported?.(type) &&
    (!upload.extensions?.length || upload.extensions.includes('.' + ext)));
  const panel = document.createElement('div');
  panel.className = 'audio-recorder';
  input.closest('label').after(panel);
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !format) {
    panel.textContent = !window.isSecureContext
      ? 'Para gravar áudio, abra o portal em HTTPS ou localhost. Você também pode anexar um arquivo.'
      : 'Este navegador não permite gravar aqui. Você pode anexar um arquivo de áudio.';
    return;
  }

  const [mimeType, extension] = format;
  const maxBytes = (upload.max_file_mb || 50) * 1024 * 1024;
  const actions = form.querySelectorAll('button[type="submit"], [data-action="finalize-request"]');
  panel.innerHTML = `
    <button type="button" class="btn btn-secondary btn-sm" data-record>${icon('mic', 18)}Gravar áudio</button>
    <button type="button" class="btn btn-sm" data-stop hidden>${icon('stop', 16)}Parar e anexar</button>
    <span class="recording-clock" role="timer" hidden></span>
    <button type="button" class="btn btn-secondary btn-sm" data-discard hidden>Descartar</button>
    <span role="status">O áudio será transcrito após o envio do pedido.</span>`;
  const start = panel.querySelector('[data-record]');
  const stop = panel.querySelector('[data-stop]');
  const discard = panel.querySelector('[data-discard]');
  const clock = panel.querySelector('[role="timer"]');
  const status = panel.querySelector('[role="status"]');
  let current = null;

  function finish(message) {
    const session = current;
    if (!session) return;
    current = null;
    clearInterval(session.timer);
    if (session.recorder?.state === 'recording') session.recorder.stop();
    stopTracks(session.stream);
    start.hidden = false;
    stop.hidden = discard.hidden = clock.hidden = true;
    actions.forEach(button => { button.disabled = false; });
    input.disabled = false;
    status.textContent = message;
    if (panel.isConnected && !signal.aborted) start.focus({ preventScroll: true });
  }

  function endRecording() {
    if (current?.recorder?.state !== 'recording') return;
    stop.disabled = true;
    status.textContent = 'Preparando áudio…';
    current.recorder.stop();
    stopTracks(current.stream);
  }

  async function record() {
    if (current || [...actions].some(button => button.disabled)) return;
    if (!hasSpace()) {
      status.textContent = 'Limite de anexos atingido. Remova um arquivo para gravar.';
      return;
    }
    const session = {};
    current = session;
    start.hidden = true;
    discard.hidden = false;
    input.disabled = true;
    actions.forEach(button => { button.disabled = true; });
    status.textContent = 'Aguardando permissão para usar o microfone…';
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      // A permissão pode chegar depois de cancelar ou sair da tela.
      if (current !== session || !panel.isConnected) {
        stopTracks(stream);
        return;
      }
      session.stream = stream;
      const recorder = new MediaRecorder(stream, { mimeType });
      session.recorder = recorder;
      const chunks = [];
      let bytes = 0;
      recorder.ondataavailable = event => {
        if (current !== session || !event.data.size) return;
        bytes += event.data.size;
        chunks.push(event.data);
        if (bytes >= maxBytes * 0.95) endRecording();
      };
      recorder.onerror = () => {
        if (current === session) finish('A gravação falhou. Tente novamente.');
      };
      recorder.onstop = () => {
        if (current !== session) return;
        if (!bytes || bytes > maxBytes) {
          finish('O áudio ficou vazio ou excedeu o limite do anexo. Grave novamente.');
          return;
        }
        const now = new Date();
        const date = now.toLocaleDateString('pt-BR').replaceAll('/', '-');
        const time = now.toLocaleTimeString('pt-BR').replaceAll(':', '-');
        const file = new File(chunks, `Gravacao ${date} ${time}.${extension}`, { type: mimeType.split(';')[0] });
        const saved = attach(file);
        finish(saved ? 'Você pode ouvir ou remover os áudios antes de enviar.' : 'Não foi possível anexar a gravação.');
      };
      recorder.start(1000);
      const started = performance.now();
      clock.textContent = '00:00';
      session.timer = setInterval(() => {
        const elapsed = Math.floor((performance.now() - started) / 1000);
        clock.textContent = [Math.floor(elapsed / 60), elapsed % 60].map(n => String(n).padStart(2, '0')).join(':');
      }, 500);
      stop.hidden = stop.disabled = clock.hidden = false;
      status.textContent = 'Gravando…';
      stop.focus({ preventScroll: true });
    } catch (error) {
      if (current === session) finish(microphoneError(error));
    }
  }

  const cancel = () => finish('Gravação descartada.');
  start.addEventListener('click', record);
  stop.addEventListener('click', endRecording);
  discard.addEventListener('click', cancel);
  form.addEventListener('reset', () => {
    cancel();
    status.textContent = 'O áudio será transcrito após o envio do pedido.';
  });
  form.addEventListener('submit', event => {
    if (!current) return;
    event.preventDefault();
    event.stopPropagation();
    status.textContent = 'Pare a gravação ou descarte o áudio antes de enviar.';
  });
  window.addEventListener('pagehide', cancel, { signal });
  signal.addEventListener('abort', cancel, { once: true });
}
