// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import starlightLinksValidator from 'starlight-links-validator';

// GitHub Pages project site: https://satnoodle.github.io/noodle-bowl/
// DOCS_SITE / DOCS_BASE let a fork or custom domain override both.
// scripts/build_docs.py reads the same DOCS_BASE to rebase Markdown links.
const site = process.env.DOCS_SITE ?? 'https://satnoodle.github.io';
const base = process.env.DOCS_BASE ?? '/noodle-bowl';

export default defineConfig({
	site,
	base,
	trailingSlash: 'always',
	integrations: [
		starlight({
			title: 'noodle-bowl',
			description:
				'Agent ingredients for Claude Code, Codex and GitHub Copilot: skills, drop-in agent instructions, hooks and GitHub workflows. Copy one folder, get one trick.',
			logo: { src: './src/assets/bowl.svg', alt: '' },
			favicon: '/favicon.svg',
			social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/satnoodle/noodle-bowl' }],
			editLink: { baseUrl: 'https://github.com/satnoodle/noodle-bowl/edit/main/site/' },
			customCss: ['./src/styles/noodle-tokens.css', './src/styles/noodle.css'],
			components: {
				Hero: './src/components/Hero.astro',
				Footer: './src/components/Footer.astro',
			},
			expressiveCode: {
				themes: ['github-dark-default', 'github-light'],
				styleOverrides: {
					borderRadius: '14px',
					borderWidth: '3px',
					borderColor: 'var(--nd-ink)',
					codeFontFamily: 'var(--sl-font-mono)',
					uiFontFamily: 'var(--sl-font)',
					frames: { shadowColor: 'transparent' },
				},
			},
			sidebar: [
				{
					label: 'Start here',
					items: [
						{ label: 'Install', slug: 'install' },
						{ label: 'Works with', slug: 'compatibility' },
						{ label: 'How it is made', slug: 'how-it-is-made' },
					],
				},
				{
					label: 'Skills',
					items: [{ label: 'All skills', slug: 'skills' }, { autogenerate: { directory: 'skills' } }],
				},
				{
					label: 'Instructions',
					items: [
						{ label: 'All instructions', slug: 'instructions' },
						{ autogenerate: { directory: 'instructions' } },
					],
				},
				{
					label: 'Hooks',
					items: [{ label: 'All hooks', slug: 'hooks' }, { autogenerate: { directory: 'hooks' } }],
				},
				{
					label: 'Workflows',
					items: [{ label: 'All workflows', slug: 'workflows' }, { autogenerate: { directory: 'workflows' } }],
				},
				{
					label: 'Project',
					items: [
						{ label: 'Changelog', slug: 'changelog' },
						{ label: 'Contributing', slug: 'contributing' },
					],
				},
			],
			plugins: [starlightLinksValidator({ errorOnRelativeLinks: true, errorOnInvalidHashes: true })],
		}),
	],
});
