import path from "node:path";
import type { NextConfig } from "next";
import { withBotId } from "botid/next/config";
import { withContentCollections } from "@content-collections/next";

const SHOTLOOM_API = process.env.SHOTLOOM_API_URL ?? "http://127.0.0.1:8765";

const nextConfig: NextConfig = {
	compiler: {
		removeConsole: process.env.NODE_ENV === "production",
	},
	reactStrictMode: true,
	productionBrowserSourceMaps: true,
	output: "standalone",
	// next/font/google scarica il font al build: dietro proxy MITM serve il cert store
	// di sistema (in Docker/rete normale e' innocuo). Robustezza vera = font self-hosted.
	experimental: {
		turbopackUseSystemTlsCerts: true,
	},
	// il bridge Shotloom e' un package sorella risolto via alias tsconfig
	// (@shotloom/bridge -> ../../packages/shotloom-bridge/src): niente dep file:
	// (EPERM su Windows), lo standalone lo include tracciando la root monorepo
	outputFileTracingRoot: path.join(process.cwd(), "../../"),
	async rewrites() {
		return [
			{
				source: "/v1/:path*",
				destination: `${SHOTLOOM_API}/v1/:path*`,
			},
		];
	},
	images: {
		remotePatterns: [
			{
				protocol: "https",
				hostname: "plus.unsplash.com",
			},
			{
				protocol: "https",
				hostname: "images.unsplash.com",
			},
			{
				protocol: "https",
				hostname: "images.marblecms.com",
			},
			{
				protocol: "https",
				hostname: "lh3.googleusercontent.com",
			},
			{
				protocol: "https",
				hostname: "avatars.githubusercontent.com",
			},
			{
				protocol: "https",
				hostname: "api.iconify.design",
			},
			{
				protocol: "https",
				hostname: "api.simplesvg.com",
			},
			{
				protocol: "https",
				hostname: "api.unisvg.com",
			},
			{
				protocol: "https",
				hostname: "cdn.brandfetch.io",
			},
		],
	},
};

export default withContentCollections(withBotId(nextConfig));
