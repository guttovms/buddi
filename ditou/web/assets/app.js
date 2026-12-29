const root = document.documentElement;
root.dataset.theme = localStorage.getItem('theme') ?? '';

function show(selector, action) {
	for (const button of document.querySelectorAll(selector)) {
		button.hidden = false;
		button.addEventListener('click', () => action(button));
	}
}

async function record(button) {
	const label = button.querySelector('span');
	const status = document.getElementById(button.dataset.status);
	const field = document.getElementById(button.dataset.into);
	const pieces = [];
	let sound;
	button.disabled = true;
	status.textContent = '';
	try {
		sound = await navigator.mediaDevices.getUserMedia({ audio: true });
	} catch {
		status.textContent = 'O navegador não liberou o microfone. Libere nas configurações do site ou digite.';
		return;
	} finally {
		button.disabled = false;
		button.focus();
	}
	const recorder = new MediaRecorder(sound, { audioBitsPerSecond: 32000 });
	const start = Date.now();
	const tick = () => {
		const seconds = Math.floor((Date.now() - start) / 1000);
		label.textContent = `Parar (${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')})`;
		if (seconds >= button.dataset.seconds) recorder.stop();
	};
	const timer = setInterval(tick, 250);
	const stopped = new Promise((resolve) => recorder.addEventListener('stop', resolve, { once: true }));
	recorder.addEventListener('dataavailable', ({ data }) => pieces.push(data));
	button.stop = () => recorder.stop();
	recorder.start();
	tick();
	await stopped;
	button.stop = null;
	clearInterval(timer);
	for (const track of sound.getTracks()) track.stop();
	button.disabled = true;
	label.textContent = 'Gravar';
	status.textContent = 'Transformando em texto…';
	try {
		const response = await fetch(button.dataset.record, { method: 'POST', body: new Blob(pieces) });
		const { text, problem } = await response.json();
		if (text) field.value = `${field.value.trim()} ${text}`.trim();
		status.textContent = problem ?? 'Confira o texto, principalmente os números, e monte o rascunho.';
	} catch {
		status.textContent = 'A gravação não pôde virar texto agora. Tente de novo ou digite.';
	}
	button.disabled = false;
	field.focus();
}

function underline(line) {
	const wanted = document.querySelector(`[data-passage="${line.dataset.line}"]`) ? line.dataset.line : '';
	for (const passage of document.querySelectorAll('[data-passage]')) {
		passage.hidden = passage.dataset.passage !== wanted;
	}
}

addEventListener('DOMContentLoaded', () => {
	show('[data-toggle-theme]', () => {
		const dark = root.dataset.theme === 'dark'
			|| (root.dataset.theme === '' && matchMedia('(prefers-color-scheme: dark)').matches);
		root.dataset.theme = dark ? 'light' : 'dark';
		localStorage.setItem('theme', root.dataset.theme);
	});
	show('[data-copy]', async (button) => {
		const field = document.getElementById(button.dataset.copy);
		const label = button.querySelector('span');
		try {
			await navigator.clipboard.writeText(field.value);
			label.textContent = 'Link copiado';
		} catch {
			field.select();
			label.textContent = 'Copie o link selecionado';
		}
	});
	show('[data-print]', () => print());
	if (navigator.mediaDevices && window.MediaRecorder) {
		show('[data-record]', (button) => (button.stop ?? (() => record(button)))());
	}
	for (const line of document.querySelectorAll('[data-line]')) {
		line.addEventListener('focusin', () => underline(line));
		line.addEventListener('pointerenter', () => underline(line));
	}
	for (const form of document.querySelectorAll('[data-busy]')) {
		const status = document.getElementById(form.dataset.busy);
		form.addEventListener('submit', (event) => {
			if (form.ariaBusy) event.preventDefault();
			form.ariaBusy = 'true';
			status.textContent = 'Montando o rascunho…';
		});
		addEventListener('pageshow', () => {
			form.ariaBusy = null;
			status.textContent = '';
		});
	}
});
