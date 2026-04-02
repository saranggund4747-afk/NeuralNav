import { useId } from "react";

/**
 * Same mark as Streamlit workspace / app.py; gradient id is unique per instance.
 */
export default function NeuralNavLogo({ size = 34, className = "" }) {
  const raw = useId().replace(/:/g, "");
  const gid = `nn-petal-${raw}`;

  return (
    <svg
      className={`block shrink-0 ${className}`}
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden
    >
      <defs>
        <linearGradient id={gid} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#c41e3a" />
          <stop offset="45%" stopColor="#ff7b29" />
          <stop offset="100%" stopColor="#ffc93d" />
        </linearGradient>
      </defs>
      <g transform="translate(32 32)">
        <g fill={`url(#${gid})`}>
          <ellipse cx="0" cy="-8" rx="13" ry="21" transform="rotate(0)" />
          <ellipse cx="0" cy="-8" rx="13" ry="21" transform="rotate(60)" />
          <ellipse cx="0" cy="-8" rx="13" ry="21" transform="rotate(120)" />
          <ellipse cx="0" cy="-8" rx="13" ry="21" transform="rotate(180)" />
          <ellipse cx="0" cy="-8" rx="13" ry="21" transform="rotate(240)" />
          <ellipse cx="0" cy="-8" rx="13" ry="21" transform="rotate(300)" />
        </g>
      </g>
      <circle cx="32" cy="32" r="9" fill="#ffffff" />
      <circle cx="32" cy="32" r="5.5" fill="#ff7b29" />
    </svg>
  );
}
