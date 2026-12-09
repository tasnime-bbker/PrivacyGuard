"use client";

import React from "react";

export function BrandLogo({ size = 36, className = "" }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={`pg-logo-svg shrink-0 ${className}`}
    >
      <defs>
        <linearGradient id="pg-brand-obsidian" x1="10" y1="8" x2="36" y2="56" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0f1722" />
          <stop offset="100%" stopColor="#1e293b" />
        </linearGradient>
        <linearGradient id="pg-brand-veridian" x1="22" y1="10" x2="54" y2="52" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#2dd4bf" />
          <stop offset="100%" stopColor="#0f766e" />
        </linearGradient>
      </defs>

      {/* Sculptural Obsidian Guardian Pillar (P-fold) */}
      <path
        d="M14 14C14 10.6863 16.6863 8 20 8H33C42.9411 8 51 16.0589 51 26C51 35.9411 42.9411 44 33 44H25V52C25 54.7614 22.7614 57 20 57C16.6863 57 14 54.3137 14 51V14Z"
        fill="url(#pg-brand-obsidian)"
        stroke="#14b8a6"
        strokeOpacity="0.45"
        strokeWidth="2"
      />

      {/* Interlocking Veridian Protective Wing */}
      <path
        d="M25 20H32.5C36.6421 20 40 23.3579 40 27.5C40 31.6421 36.6421 35 32.5 35H25V20Z"
        fill="url(#pg-brand-veridian)"
      />
      <path
        d="M29 44.5C38.5 43.2 46.5 36.8 49.5 28C51.6 34.4 50.4 42.1 45.2 47.6C40.5 52.6 33.4 55.2 26.8 54.4L29 44.5Z"
        fill="url(#pg-brand-veridian)"
      />

      {/* Volt Signal Node */}
      <circle cx="50" cy="14" r="5.5" fill="#c7f241" stroke="#0f1722" strokeWidth="2" />
    </svg>
  );
}
