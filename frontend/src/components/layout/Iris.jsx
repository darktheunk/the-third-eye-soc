// The contours follow the eyelids at the centre and flatten toward the edges.
export function Iris() {
  return (
    <aside aria-hidden="true" className="hidden lg:flex items-center overflow-hidden bg-[#071936]">
      <svg viewBox="-360 -400 720 800" className="w-full" fill="none" stroke="#649cff">
        {[-1, 1].map(side => (
          <g key={side} transform={`scale(1 ${side})`}>
            {Array.from({ length: 46 }, (_, i) => {
              const y = i * 10;
              const peak = 215 + y * 0.65;
              return <path key={i} opacity={0.95 - i / 50} d={`M-420 ${y + 60} Q-340 ${y + 60} -250 ${y} Q0 ${-peak + y * 2} 250 ${y} Q340 ${y + 60} 420 ${y + 60}`} transform="scale(1 -1)" />;
            })}
          </g>
        ))}
        <circle r="106" fill="#071936" stroke="#bfdbfe" />
        {Array.from({ length: 144 }, (_, i) => (
          <path key={i} transform={`rotate(${i * 2.5})`} d={`M0 48L0 ${i % 6 ? 84 + 10 * Math.sin(i * 3) : 101}`} stroke={i % 3 ? "#458afa" : "#b4dcff"} />
        ))}
        <circle r="42" stroke="#cde7ff" />
        <circle r="13" fill="#60a5fa" stroke="none" />
      </svg>
    </aside>
  );
}
