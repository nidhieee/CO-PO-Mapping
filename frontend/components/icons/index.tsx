import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

/** The app logo — the only hand-drawn SVG. Every other icon comes from lucide-react. */
export function LogoIcon(props: IconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="32"
      height="32"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      {...props}
    >
      <rect width="32" height="32" rx="8" fill={props.fill || "var(--color-primary)"} />
      <path
        d="M8 22V10a2 2 0 0 1 2-2h4a4 4 0 0 1 0 8h-4"
        stroke={props.stroke || "white"}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="22" cy="16" r="5" stroke={props.stroke || "white"} strokeWidth="2" />
    </svg>
  );
}
