import { useState, useEffect } from "react";

export function useCountUp(targetValue, duration = 1200) {
  const [displayValue, setDisplayValue] = useState(() => {
    // If it's a compound string like "94/100" or has commas like "17,483"
    return typeof targetValue === "number" ? 0 : targetValue;
  });

  const str = String(targetValue);
  const number = str.match(/[\d,.]+/)?.[0];
  const targetNum = parseFloat(number?.replace(/,/g, ""));

  useEffect(() => {
    if (!Number.isFinite(targetNum)) return;

    let startTime = null;
    let animationFrameId = null;

    const animate = (currentTime) => {
      if (!startTime) startTime = currentTime;
      const progress = Math.min((currentTime - startTime) / duration, 1);
      
      // Smooth easeOutExpo curve
      const easeProgress = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
      const currentNum = Math.floor(targetNum * easeProgress);

      const formattedNum = str.includes(",")
        ? currentNum.toLocaleString()
        : String(currentNum);

      const replaced = str.replace(number, formattedNum);
      setDisplayValue(replaced);

      if (progress < 1) {
        animationFrameId = requestAnimationFrame(animate);
      } else {
        setDisplayValue(str);
      }
    };

    animationFrameId = requestAnimationFrame(animate);

    return () => {
      if (animationFrameId) cancelAnimationFrame(animationFrameId);
    };
  }, [str, number, targetNum, duration]);

  return Number.isFinite(targetNum) ? displayValue : targetValue;
}
