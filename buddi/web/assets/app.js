const root = document.documentElement;
root.dataset.theme = localStorage.getItem('theme') ?? '';

function show(selector, action) {
	for (const button of document.querySelectorAll(selector)) {
		button.hidden = false;
		button.addEventListener('click', () => action(button));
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
});
