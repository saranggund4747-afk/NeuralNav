import { useId } from "react";

/**
 * Minion bot — orange / warm robot face (distinct from NeuralNav flower logo).
 */
export default function MinionRobotIcon({ size = 28, className = "" }) {
  const uid = useId().replace(/:/g, "");
  const gHead = `minion-head-${uid}`;
  const gFace = `minion-face-${uid}`;

  return (
    <svg
      className={`block shrink-0 ${className}`}
      width={size}
      height={size}
      viewBox="0 0 48 48"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden
    >
      <defs>
        <linearGradient id={gHead} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#fed7aa" />
          <stop offset="100%" stopColor="#fb923c" />
        </linearGradient>
        <linearGradient id={gFace} x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fff7ed" />
          <stop offset="100%" stopColor="#ffedd5" />
        </linearGradient>
      </defs>
      <rect
        x="10"
        y="16"
        width="28"
        height="24"
        rx="6"
        fill={`url(#${gFace})`}
        stroke="#ea580c"
        strokeWidth="1.5"
      />
      <rect
        x="14"
        y="8"
        width="20"
        height="12"
        rx="3"
        fill={`url(#${gHead})`}
        stroke="#c2410c"
        strokeWidth="1.2"
      />
      <circle cx="18" cy="14" r="2.5" fill="#1c1917" />
      <circle cx="30" cy="14" r="2.5" fill="#1c1917" />
      <circle cx="19" cy="13" r="0.7" fill="#fff" opacity="0.9" />
      <circle cx="31" cy="13" r="0.7" fill="#fff" opacity="0.9" />
      <line x1="24" y1="10" x2="24" y2="5.5" stroke="#c2410c" strokeWidth="2" strokeLinecap="round" />
      <circle cx="24" cy="4" r="2.5" fill="#FF6B24" stroke="#ea580c" strokeWidth="0.8" />
      <rect x="16" y="22" width="16" height="10" rx="2" fill="#ffffff" stroke="#fdba74" strokeWidth="1.2" />
      <path
        d="M 20 27 Q 24 30 28 27"
        fill="none"
        stroke="#ea580c"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <rect x="6" y="24" width="4" height="8" rx="1.5" fill="#fdba74" stroke="#ea580c" strokeWidth="0.9" />
      <rect x="38" y="24" width="4" height="8" rx="1.5" fill="#fdba74" stroke="#ea580c" strokeWidth="0.9" />
      <rect x="18" y="40" width="5" height="6" rx="1" fill="#ea580c" />
      <rect x="25" y="40" width="5" height="6" rx="1" fill="#ea580c" />
    </svg>
  );
}
