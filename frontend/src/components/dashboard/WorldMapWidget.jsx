import { DetectionPaths } from "./DetectionPaths";
import { mapEndpoints, detectionsForMap } from "./detectionMap";
import React, { useState, useMemo, useRef, useEffect, useLayoutEffect } from "react";
import {
  Globe,
  Plus,
  Minus,
  Navigation,
  GitCommit,
  Maximize2,
  Minimize2,
  ChevronDown,
  ChevronUp,
  Shield,
  Zap,
  X,
} from "lucide-react";
import * as d3Geo from "d3-geo";
import * as topojson from "topojson-client";
import worldData from "world-atlas/countries-110m.json";

import { MapSkeleton } from "../common/SkeletonLoader";
import { Tooltip } from "../common/Tooltip";

const SVG_WIDTH = 960;
const SVG_HEIGHT = 480;
const severityColors = { Critical: "#f43f5e", High: "#f97316", Medium: "#0ea5e9", Low: "#64748b" };

// Threat type color lookup per requirement:
// Ransomware=blue (#3B82F6), Phishing=red (#EF4444), Brute Force=orange (#F97316), DDoS=yellow (#EAB308), Malware=green (#10B981), Benign=slate (#94A3B8)
const threatTypeColors = {
  Ransomware: "#3B82F6",
  Phishing: "#EF4444",
  "Brute Force": "#F97316",
  DDoS: "#EAB308",
  Malware: "#10B981",
  Benign: "#94A3B8",
};


export const WorldMapWidget = ({ isLoading, alerts: records = [], connections = false }) => {
  const alerts = useMemo(() => detectionsForMap(records), [records]);
  const [view, setView] = useState(null);
  
  const { dynamicAttackOrigins, dynamicAttackVectors } = useMemo(() => {
    if (!alerts || alerts.length === 0) {
      return { dynamicAttackOrigins: [], dynamicAttackVectors: [] };
    }

    const sources = new Map();
    const dynamicAttackVectors = [];
    for (const item of alerts) {
      const evidence = item.raw?.evidence;
      const { origin, target, simulated } = mapEndpoints(item);
      const color = item.review === "review" ? "#fbbf24"
        : threatTypeColors[item.attackType] || severityColors[item.severity] || "#3b82f6";
      const ip = item.source;
      if (!sources.has(ip)) {
        sources.set(ip, {
          code: ip, country: ip, flag: "", count: 0, color, coordinates: origin,
          threatType: item.attackType, lastSeen: item.timestamp, status: item.status,
          topAsn: evidence?.source_asn ?? "Unavailable", recentIoc: ip,
        });
      }
      const source = sources.get(ip);
      if (item.review === "review") source.color = color;
      source.coordinates ??= origin;
      source.count++;
      if (origin && target) {
        dynamicAttackVectors.push({ id: item.id, simulated, originCoords: origin, destCoords: target, color, threatType: item.attackType });
      }
    }
    const dynamicAttackOrigins = [...sources.values()].sort((a, b) => b.count - a.count);
    for (const source of dynamicAttackOrigins) source.percentage = source.count / alerts.length * 100;
    return { dynamicAttackOrigins, dynamicAttackVectors };
  }, [alerts]);

  // Pan & Zoom state
  const [zoomLevel, setZoomLevel] = useState(1);
  const [panOffset, setPanOffset] = useState({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });

  // Map Feature Toggles
  const [selectedRegion, setSelectedRegion] = useState("All Regions");
  const [showRegionDropdown, setShowRegionDropdown] = useState(false);
  const regionPicker = useRef(null);
  const regionButton = useRef(null);
  useEffect(() => {
    if (!showRegionDropdown) return;
    const dismiss = (event) => {
      if (!regionPicker.current?.contains(event.target)) setShowRegionDropdown(false);
    };
    const escape = (event) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setShowRegionDropdown(false);
      regionButton.current?.focus();
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("focusin", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("focusin", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [showRegionDropdown]);

  const [showAttackRoutes, setShowAttackRoutes] = useState(true);
  const showGraticule = true;
  const [isGlobeView, setIsGlobeView] = useState(false); // Toggle between Natural Earth & Orthographic
  const [isFullscreen, setIsFullscreen] = useState(false);
  const dialogRef = useRef(null);
  const fullscreenButton = useRef(null);
  const restoreFocus = useRef(false);
  useLayoutEffect(() => {
    if (isLoading) return;
    if (!isFullscreen) {
      if (restoreFocus.current) fullscreenButton.current?.focus({ preventScroll: true });
      restoreFocus.current = false;
      return;
    }
    restoreFocus.current = true;
    const dialog = dialogRef.current;
    const root = document.documentElement;
    const previousOverflow = root.style.overflow;
    dialog.showModal();
    root.style.overflow = "hidden";
    fullscreenButton.current?.focus({ preventScroll: true });
    return () => {
      dialog.close();
      root.style.overflow = previousOverflow;
    };
  }, [isFullscreen, isLoading]);

  const [isTopOriginsCollapsed, setIsTopOriginsCollapsed] = useState(true);
  const [globeRotation, setGlobeRotation] = useState(0);

  // Rotate globe when in globe view
  useEffect(() => {
    let animationFrame;
    if (isGlobeView) {
      const rotate = () => {
        setGlobeRotation((prev) => (prev + 0.3) % 360);
        animationFrame = requestAnimationFrame(rotate);
      };
      animationFrame = requestAnimationFrame(rotate);
    }
    return () => cancelAnimationFrame(animationFrame);
  }, [isGlobeView]);

  // Interactive Hover and Popover States
  const [hoveredOrigin, setHoveredOrigin] = useState(null);
  const [hoveredCountry, setHoveredCountry] = useState(null);
  const [hoveredVectorId, setHoveredVectorId] = useState(null);
  const [selectedNodeDetails, setSelectedNodeDetails] = useState(null);
  const [tooltipPos, setTooltipPos] = useState({ x: 0, y: 0 });

  const svgRef = useRef(null);
  const popoverRef = useRef(null);

  // Close popover on outside click
  useEffect(() => {
    const handleOutsideClick = (e) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target)) {
        // If clicked outside popover and not on a node
        if (!e.target.closest(".interactive-node")) {
          setSelectedNodeDetails(null);
        }
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  // Map Projection calculation (Natural Earth vs Orthographic)
  const { countryFeatures, bordersMesh, graticuleLines, projection, geoPath } = useMemo(() => {
    let proj;
    if (isGlobeView) {
      proj = d3Geo
        .geoOrthographic()
        .scale(190)
        .translate([SVG_WIDTH / 2, SVG_HEIGHT / 2 + 10])
        .clipAngle(90)
        .rotate([globeRotation, -10]);
    } else {
      proj = d3Geo
        .geoNaturalEarth1()
        .scale(152)
        .translate([SVG_WIDTH / 2, SVG_HEIGHT / 2 + 15]);
    }

    const pathGen = d3Geo.geoPath().projection(proj);
    const countries = topojson.feature(worldData, worldData.objects.countries).features;
    const borders = topojson.mesh(worldData, worldData.objects.countries, (a, b) => a !== b);
    const graticule = d3Geo.geoGraticule10();

    return {
      countryFeatures: countries,
      bordersMesh: borders,
      graticuleLines: graticule,
      projection: proj,
      geoPath: pathGen,
    };
  }, [isGlobeView, globeRotation]);

  // Projected 2D screen positions
  const projectedOrigins = useMemo(() => {
    return dynamicAttackOrigins.filter(orig => orig.coordinates).map((orig) => {
      const coords = projection(orig.coordinates);
      return {
        ...orig,
        screenX: coords ? coords[0] : 0,
        screenY: coords ? coords[1] : 0,
        visible: coords !== null,
      };
    });
  }, [projection, dynamicAttackOrigins]);

  const projectedAttackVectors = useMemo(() => {
    return dynamicAttackVectors.map((atk) => {
      const start = projection(atk.originCoords);
      const end = projection(atk.destCoords);
      if (!start || !end) return null;

      const [x1, y1] = start;
      const [x2, y2] = end;

      const dx = x2 - x1;
      const dy = y2 - y1;
      const dist = Math.sqrt(dx * dx + dy * dy);
      const midX = (x1 + x2) / 2;
      const arcHeight = Math.min(Math.max(dist * 0.35, 30), 85);
      const midY = (y1 + y2) / 2 - arcHeight;

      const pathData = `M ${x1} ${y1} Q ${midX} ${midY} ${x2} ${y2}`;
      const color = threatTypeColors[atk.threatType] || atk.color;

      return {
        ...atk,
        x1,
        y1,
        x2,
        y2,
        midX,
        midY,
        pathData,
        color,
      };
    }).filter(Boolean);
  }, [projection, dynamicAttackVectors]);

  // Pan & Zoom Handlers with clamping
  const handleMouseDown = (e) => {
    if (e.button !== 0) return;
    setIsDragging(true);
    setDragStart({ x: e.clientX - panOffset.x, y: e.clientY - panOffset.y });
  };

  const handleMouseMove = (e) => {
    if (isDragging) {
      const maxPan = 400 * zoomLevel;
      const newX = Math.min(Math.max(e.clientX - dragStart.x, -maxPan), maxPan);
      const newY = Math.min(Math.max(e.clientY - dragStart.y, -maxPan), maxPan);
      setPanOffset({ x: newX, y: newY });
    }

    if (svgRef.current) {
      const rect = svgRef.current.getBoundingClientRect();
      setTooltipPos({
        x: e.clientX - rect.left,
        y: e.clientY - rect.top,
      });
    }
  };

  const handleMouseUp = () => setIsDragging(false);

  const handleWheel = (e) => {
    e.preventDefault();
    const zoomDelta = e.deltaY > 0 ? -0.15 : 0.15;
    setZoomLevel((prev) => Math.min(Math.max(prev + zoomDelta, 0.8), 3.5));
  };

  const handleZoomIn = () => setZoomLevel((prev) => Math.min(prev + 0.3, 3.5));
  const handleZoomOut = () => setZoomLevel((prev) => Math.max(prev - 0.3, 0.8));
  const handleReset = () => {
    setZoomLevel(1);
    setPanOffset({ x: 0, y: 0 });
    setSelectedRegion("All Regions");
  };

  const handleSelectRegion = (region) => {
    setSelectedRegion(region);
    regionButton.current?.focus();
    setShowRegionDropdown(false);

    if (region === "All Regions") {
      setZoomLevel(1);
      setPanOffset({ x: 0, y: 0 });
    } else if (region === "North America") {
      setZoomLevel(1.9);
      setPanOffset({ x: 260, y: 30 });
    } else if (region === "Europe & EMEA") {
      setZoomLevel(2.4);
      setPanOffset({ x: -40, y: 20 });
    } else if (region === "Indo-Pacific (IPAC)") {
      setZoomLevel(1.8);
      setPanOffset({ x: -280, y: 0 });
    } else if (region === "Latin America") {
      setZoomLevel(1.8);
      setPanOffset({ x: 190, y: -130 });
    }
  };

  if (isLoading) {
    return <MapSkeleton />;
  }

  const network = view ? view === "network" : projectedOrigins.length === 0;
  const demoCount = dynamicAttackVectors.filter(vector => vector.simulated).length;

  const regions = [
    "All Regions",
    "North America",
    "Europe & EMEA",
    "Indo-Pacific (IPAC)",
    "Latin America",
  ];

  const Container = isFullscreen ? "dialog" : "div";
  return (
    <Container
      ref={dialogRef}
      aria-label={connections ? "TCP peers" : "Alert sources"}
      onCancel={isFullscreen ? () => setIsFullscreen(false) : undefined}
      className={`flex flex-col overflow-hidden bg-white dark:bg-[#121216] text-slate-800 dark:text-slate-100 ${
        isFullscreen
          ? "fixed inset-0 m-0 h-[100dvh] w-full max-h-none max-w-none border-0 p-0"
          : "relative h-full min-h-[500px] rounded-lg border border-slate-200/80 dark:border-white/[0.08]"
      }`}
    >
      {/* CARD HEADER */}
      <div className="px-3 py-2 sm:px-5 sm:py-3 shrink-0 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-zinc-800/80 relative z-20">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-blue-50 dark:bg-blue-950/60 text-blue-600 dark:text-cyan-300 border border-blue-100 dark:border-blue-800/60 shadow-xs">
            <Globe className="w-4 h-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-[15px] font-semibold text-slate-900 dark:text-[#fafafa] leading-none">
                {connections ? "TCP peers" : "Alert sources"}
              </h2>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              {alerts.length} {connections ? "connections" : "detections"}
              {!network && ` · ${dynamicAttackVectors.length} routes`}
              {!network && demoCount > 0 && (
                <span className="ml-2 font-medium text-amber-700 dark:text-amber-300">
                  {demoCount} simulated
                </span>
              )}
            </p>
          </div>
        </div>

        {/* Region Filter & Fullscreen Toggle */}
        <div className="flex min-w-0 max-w-full items-center gap-2">
          <button type="button" className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
            onClick={() => setView(network ? "world" : "network")}>
            {network ? "World map" : "Network paths"}
          </button>
          {!network && (
          <div className="relative min-w-0" ref={regionPicker}>
              <button
                ref={regionButton}
                type="button"
                onClick={() => setShowRegionDropdown(open => !open)}
                aria-expanded={showRegionDropdown}
                aria-label="Filter region"
                className="flex max-w-full items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-700 shadow-xs transition-colors"
              >
                <span className="truncate">{selectedRegion}</span>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
              </button>

            {showRegionDropdown && (
              <div className="absolute right-0 mt-1.5 w-48 bg-white dark:bg-[#121216] rounded-xl shadow-2xl border border-slate-200 dark:border-slate-700 py-1.5 z-30 animate-in fade-in zoom-in-95 backdrop-blur-xl">
                {regions.map((reg) => (
                  <button
                    key={reg}
                    onClick={() => handleSelectRegion(reg)}
                    className={`w-full text-left px-3.5 py-1.5 text-xs font-medium flex items-center justify-between transition-colors ${
                      selectedRegion === reg
                        ? "bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-cyan-300 font-bold"
                        : "text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800"
                    }`}
                  >
                    <span>{reg}</span>
                    {selectedRegion === reg && (
                      <span className="w-1.5 h-1.5 rounded-full bg-blue-600 dark:bg-blue-400" />
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>

          )}
          {/* Fullscreen Expand Button */}
          <Tooltip content={isFullscreen ? "Exit Fullscreen" : "Expand Fullscreen"} position="bottom">
            <button
              ref={fullscreenButton}
              type="button"
              onClick={() => setIsFullscreen(!isFullscreen)}
              aria-label={isFullscreen ? "Exit Fullscreen" : "Expand Fullscreen"}
              className="p-1.5 rounded-xl text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-xs transition-colors"
            >
              {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            </button>
          </Tooltip>
        </div>
      </div>

      {network ? <DetectionPaths alerts={alerts} fullscreen={isFullscreen} connections={connections} /> : (
      <>
      <div
        className={`relative isolate flex-1 bg-[#0a0b0f] overflow-hidden flex items-center justify-center select-none cursor-grab active:cursor-grabbing ${isFullscreen ? "min-h-0" : "min-h-[380px]"}`}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
        onWheel={handleWheel}
        ref={svgRef}
      >
        {/* Deep space radial glow */}
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_45%,#E2E8F0_0%,#F8FAFC_80%)] dark:bg-[radial-gradient(circle_at_50%_45%,#181b22_0%,#0a0b0f_80%)] pointer-events-none opacity-90" />

        {/* Ambient coordinate crosshair overlay */}
        <div
          className="absolute inset-0 opacity-20 dark:opacity-10 pointer-events-none"
          style={{
            backgroundImage: `radial-gradient(circle, #67e8f9 1px, transparent 1px)`,
            backgroundSize: "28px 28px",
          }}
        />

        {/* REALISTIC SVG WORLD MAP */}
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className={isFullscreen ? "absolute inset-0 size-full" : "w-full h-full max-h-[500px]"}
          preserveAspectRatio="xMidYMid meet"
          style={{
            transform: `translate(${panOffset.x}px, ${panOffset.y}px) scale(${zoomLevel})`,
            transformOrigin: "center center",
            transition: isDragging ? "none" : "transform 0.25s ease-out",
          }}
        >
          <defs>
            <filter id="laserGlowRealistic" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur in="SourceGraphic" stdDeviation="2.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>

            <filter id="hubGlow" x="-100%" y="-100%" width="300%" height="300%">
              <feGaussianBlur in="SourceGraphic" stdDeviation="4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* 1. GRATICULE (Lat / Long grid) */}
          {showGraticule && (
            <path
              d={geoPath(graticuleLines)}
              fill="none"
              className="stroke-slate-200 dark:stroke-[#181b22]"
              strokeWidth="0.6"
              strokeDasharray="2 3"
              opacity="0.75"
            />
          )}

          {/* 2. REALISTIC WORLD LANDMASSES */}
          <g className="world-landmasses">
            {countryFeatures.map((country, idx) => {
              const isHovered = hoveredCountry === country.id;
              return (
                <path
                  key={country.id || idx}
                  d={geoPath(country)}
                  className={`transition-colors duration-150 cursor-pointer stroke-slate-300 dark:stroke-[#3b4350] ${isHovered ? "fill-slate-200 dark:fill-[#155e75]" : "fill-slate-100 dark:fill-[#252933]"}`}
                  strokeWidth="0.45"
                  onMouseEnter={() => setHoveredCountry(country.id)}
                  onMouseLeave={() => setHoveredCountry(null)}
                />
              );
            })}

            {bordersMesh && (
              <path
                d={geoPath(bordersMesh)}
                fill="none"
                className="stroke-slate-300 dark:stroke-[#334155]"
                strokeWidth="0.5"
                strokeOpacity="0.75"
              />
            )}
          </g>

          {/* 3. ANIMATED BALLISTIC ATTACK ARCS */}
          {showAttackRoutes && (
            <g className="attack-trajectories">
              {projectedAttackVectors.map((vector) => {
                const isHoveredLine = hoveredVectorId === vector.id;
                const isDimmed = hoveredVectorId !== null && !isHoveredLine;

                return (
                  <g
                    key={vector.id}
                    onMouseEnter={() => setHoveredVectorId(vector.id)}
                    onMouseLeave={() => setHoveredVectorId(null)}
                    className="cursor-pointer"
                  >
                    <title>{`${vector.threatType || "Detection"}${vector.simulated ? " (simulated route)" : ""}`}</title>
                    <circle cx={vector.x2} cy={vector.y2} r="4" fill={vector.color} stroke="white" strokeWidth="1.5" />
                    {/* Background Faint Glow Path */}
                    <path
                      d={vector.pathData}
                      fill="none"
                      stroke={vector.color}
                      strokeWidth={isHoveredLine ? 3 : 1.2}
                      strokeOpacity={isDimmed ? 0.15 : isHoveredLine ? 0.5 : 0.25}
                      className="transition-all duration-150"
                    />

                    {/* Flowing Laser Dash Path */}
                    <path
                      d={vector.pathData}
                      fill="none"
                      stroke={vector.color}
                      strokeWidth={isHoveredLine ? 3.5 : 2}
                      strokeOpacity={isDimmed ? 0.3 : 1}
                      className="attack-arc-anim transition-all duration-150"
                      filter="url(#laserGlowRealistic)"
                    />

                    {/* Moving Gradient Pulse / Traveling Particle Bullet (Looping continuously) */}
                    <circle
                      r={isHoveredLine ? "3.5" : "2.5"}
                      fill="#FFFFFF"
                      opacity={isDimmed ? 0.3 : 1}
                      filter="url(#laserGlowRealistic)"
                    >
                      <animateMotion
                        path={vector.pathData}
                        dur={vector.speed || "2.2s"}
                        repeatCount="indefinite"
                      />
                    </circle>

                    <circle
                      r={isHoveredLine ? "6" : "4.5"}
                      fill={vector.color}
                      fillOpacity={isDimmed ? 0.2 : 0.6}
                      filter="url(#laserGlowRealistic)"
                    >
                      <animateMotion
                        path={vector.pathData}
                        dur={vector.speed || "2.2s"}
                        repeatCount="indefinite"
                      />
                    </circle>
                  </g>
                );
              })}
            </g>
          )}

          {/* 4. TOP SOURCE IPs NODES (Interactive onClick & onHover) */}
          <g className="attack-origin-nodes">
            {projectedOrigins.map((orig) => {
              if (!orig.visible) return null;
              const isHovered = hoveredOrigin?.code === orig.code;
              const isSelected = selectedNodeDetails?.code === orig.code;

              return (
                <g
                  key={orig.code}
                  className="cursor-pointer group interactive-node"
                  transform={`translate(${orig.screenX}, ${orig.screenY})`}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedNodeDetails({
                      type: "origin",
                      title: `${orig.flag} ${orig.country}`,
                      count: orig.count,
                      threatType: orig.threatType,
                      lastSeen: orig.lastSeen,
                      asn: orig.topAsn,
                      ioc: orig.recentIoc,
                      status: orig.status,
                    });
                  }}
                  onMouseEnter={() => setHoveredOrigin(orig)}
                  onMouseLeave={() => setHoveredOrigin(null)}
                >
                  {/* Outer Pulsing Ping Ring */}
                  <circle
                    r={isHovered || isSelected ? "12" : "9"}
                    fill="none"
                    stroke={orig.color}
                    strokeWidth={isHovered ? "2" : "1.5"}
                    opacity="0.85"
                    className="animate-ping"
                  />

                  {/* Secondary Glow */}
                  <circle
                    r={isHovered || isSelected ? "8" : "6"}
                    fill={orig.color}
                    fillOpacity="0.4"
                    filter="url(#laserGlowRealistic)"
                  />

                  {/* Core Node Point */}
                  <circle
                    r={isHovered || isSelected ? "5.5" : "4"}
                    fill={orig.color}
                    stroke="#FFFFFF"
                    strokeWidth={isHovered ? "2" : "1.5"}
                    className="transition-all duration-150"
                  />

                  {/* Geographic Tag Label */}
                  <text
                    x="8"
                    y="3.5"
                    fill="#E2E8F0"
                    fontSize="9.5"
                    fontWeight="700"
                    fontFamily="Inter, sans-serif"
                    className="drop-shadow-md select-none pointer-events-none"
                  >
                    {orig.flag} {orig.country}
                  </text>
                </g>
              );
            })}
          </g>

        </svg>

        {/* COLLAPSIBLE TOP SOURCE IPs OVERLAY CARD (Top-Right) */}
        <div
          hidden={showRegionDropdown}
          onMouseDown={event => event.stopPropagation()}
          onWheel={event => event.stopPropagation()}
          className={`absolute top-3 right-3 z-20 bg-white/90 dark:bg-[#101013]/90 backdrop-blur-md rounded-xl border border-slate-200 dark:border-zinc-800/90 p-3 shadow-2xl transition-all duration-200 pointer-events-auto ${
            isTopOriginsCollapsed ? "w-44" : "w-56 sm:w-64"
          }`}
        >
          <div className="flex items-center justify-between pb-1.5 border-b border-slate-200 dark:border-zinc-800">
            <span className="text-[10px] font-bold text-slate-700 dark:text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
              <Zap className="w-3 h-3 text-amber-400" /> TOP SOURCE IPs
            </span>
            <Tooltip content={isTopOriginsCollapsed ? "Expand panel" : "Collapse panel"} position="left">
              <button
                onClick={() => setIsTopOriginsCollapsed(!isTopOriginsCollapsed)}
                className="p-1 text-slate-400 hover:text-slate-900 dark:hover:text-white rounded hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                aria-label="Toggle panel collapse"
              >
                {isTopOriginsCollapsed ? (
                  <ChevronDown className="w-3.5 h-3.5" />
                ) : (
                  <ChevronUp className="w-3.5 h-3.5" />
                )}
              </button>
            </Tooltip>
          </div>

          {!isTopOriginsCollapsed && (
            <div className="space-y-1.5 mt-2 max-h-48 overflow-auto">
              {dynamicAttackOrigins.map((item) => (
                <div
                  key={item.code}
                  onMouseEnter={() => setHoveredOrigin(item)}
                  onMouseLeave={() => setHoveredOrigin(null)}
                  onClick={() => {
                    setSelectedNodeDetails({
                      type: "origin",
                      title: `${item.flag} ${item.country}`,
                      count: item.count,
                      threatType: item.threatType,
                      lastSeen: item.lastSeen,
                      asn: item.topAsn,
                      ioc: item.recentIoc,
                      status: item.status,
                    });
                  }}
                  className={`flex items-center justify-between py-1 px-1.5 rounded-lg transition-colors cursor-pointer text-xs ${
                    hoveredOrigin?.code === item.code
                      ? "bg-slate-100 dark:bg-slate-800 text-white"
                      : "hover:bg-slate-800/60 text-slate-300"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span className="text-sm">{item.flag}</span>
                    <span className="font-medium truncate max-w-[130px]">{item.country}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-10 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden hidden sm:block">
                      <div
                        className="h-full rounded-full transition-all duration-300"
                        style={{
                          width: `${item.percentage}%`,
                          backgroundColor: item.color,
                        }}
                      />
                    </div>
                    <span className="font-mono text-slate-800 dark:text-slate-200 font-bold text-[11px]">
                      {item.count.toLocaleString()}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* MAP CONTROLS TOOLBAR (Responsive bottom-left or bottom center on mobile) */}
        <div className="absolute bottom-3 left-3 z-20 flex items-center gap-1 bg-slate-900/90 dark:bg-[#101013]/90 backdrop-blur-md p-1.5 rounded-xl border border-slate-200 dark:border-zinc-800 shadow-xl pointer-events-auto">
          <Tooltip content="Zoom in (+)" position="top">
            <button
              onClick={handleZoomIn}
              aria-label="Zoom in"
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </Tooltip>

          <Tooltip content="Zoom out (-)" position="top">
            <button
              onClick={handleZoomOut}
              aria-label="Zoom out"
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>
          </Tooltip>

          <div className="w-[1px] h-4 bg-slate-100 dark:bg-slate-800 my-auto" />

          <Tooltip content="Reset default view" position="top">
            <button
              onClick={handleReset}
              aria-label="Reset view"
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <Navigation className="w-3.5 h-3.5" />
            </button>
          </Tooltip>

          <Tooltip content={isGlobeView ? "Switch to Flat Projection" : "Switch to Globe View"} position="top">
            <button
              onClick={() => setIsGlobeView(!isGlobeView)}
              aria-label="Toggle globe projection"
              className={`p-1.5 rounded-lg transition-colors ${
                isGlobeView ? "text-indigo-400 bg-indigo-500/20" : "text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <Globe className="w-3.5 h-3.5" />
            </button>
          </Tooltip>

          <Tooltip content={showAttackRoutes ? "Hide trajectories" : "Show trajectories"} position="top">
            <button
              onClick={() => setShowAttackRoutes(!showAttackRoutes)}
              aria-label="Toggle trajectories"
              aria-pressed={showAttackRoutes}
              className={`p-1.5 rounded-lg transition-colors ${
                showAttackRoutes ? "text-blue-400 bg-blue-500/20" : "text-slate-500 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <GitCommit className="w-3.5 h-3.5" />
            </button>
          </Tooltip>
        </div>

        {/* HOVER TOOLTIP */}
        {hoveredOrigin && !selectedNodeDetails && (
          <div
            className="absolute z-30 pointer-events-none bg-white/95 dark:bg-slate-950/95 text-slate-900 dark:text-white p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 shadow-2xl text-xs backdrop-blur-md animate-in fade-in zoom-in-95"
            style={{
              left: Math.min(Math.max(tooltipPos.x + 12, 10), 650),
              top: Math.min(Math.max(tooltipPos.y - 60, 10), 320),
            }}
          >
            <div className="flex items-center gap-2 font-bold mb-1">
              <span>{hoveredOrigin.flag}</span>
              <span>{hoveredOrigin.country}</span>
              <span className="font-mono text-amber-400">({hoveredOrigin.count.toLocaleString()} {connections ? "connections" : "alerts"})</span>
            </div>
            <p className="text-[10px] text-slate-400 font-mono">Click dot for full forensic intelligence</p>
          </div>
        )}

        {/* CLICKED NODE DETAIL POPOVER (Floating Modal/Card) */}
        {selectedNodeDetails && (
          <div
            ref={popoverRef}
            className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 z-40 w-80 bg-white/98 dark:bg-slate-900/98 text-slate-900 dark:text-white p-4 rounded-2xl border border-slate-200 dark:border-slate-700 shadow-2xl backdrop-blur-xl animate-in zoom-in-95 duration-200"
          >
            <div className="flex items-start justify-between pb-2 mb-3 border-b border-slate-200 dark:border-zinc-800">
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-blue-500/20 text-blue-400 border border-blue-500/30">
                  <Shield className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-xs font-bold text-slate-900 dark:text-slate-100">{selectedNodeDetails.title}</h3>
                  <span className="text-[10px] font-mono text-slate-400">STATUS: {selectedNodeDetails.status}</span>
                </div>
              </div>
              <button
                onClick={() => setSelectedNodeDetails(null)}
                className="text-slate-400 hover:text-slate-900 dark:hover:text-white p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
                aria-label="Close intelligence popover"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2 text-xs font-mono">
              <div className="flex justify-between text-slate-400">
                <span>{connections ? "Connections:" : "Loaded alerts:"}</span>
                <strong className="text-white font-bold">{selectedNodeDetails.count.toLocaleString()}</strong>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Latest type:</span>
                <strong className="text-amber-400">{selectedNodeDetails.threatType}</strong>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Autonomous System:</span>
                <span className="text-slate-700 dark:text-slate-300 truncate max-w-[140px]">{selectedNodeDetails.asn}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Observed Ingress:</span>
                <span className="text-emerald-400">{selectedNodeDetails.ioc}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Last Telemetry:</span>
                <span className="text-slate-300">{selectedNodeDetails.lastSeen}</span>
              </div>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-200 dark:border-zinc-800 flex gap-2">
              <button
                onClick={() => setSelectedNodeDetails(null)}
                className="flex-1 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-800 dark:text-slate-200 transition-colors"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}

      </div>

      </>
      )}
      <div className="px-5 py-2.5 bg-slate-50 dark:bg-[#101013] border-t border-slate-100 dark:border-zinc-800/80 flex flex-wrap items-center justify-between text-xs text-slate-500 dark:text-slate-400 gap-2">
        {network ? (connections ? "TCP peers ordered by total traffic" : "Newest detections first · Dashed lines indicate open alerts")
          : !showAttackRoutes ? "Trajectories hidden. Use the route toggle to show them."
          : <>
              {demoCount > 0 && <span>Demo routes use illustrative locations.</span>}
              {dynamicAttackVectors.length < alerts.length && (
                <span>{alerts.length - dynamicAttackVectors.length} missing endpoint locations · See Network paths</span>
              )}
              {!alerts.length && <span>{connections ? "No incoming data on established connections." : "No detections in the selected period."}</span>}
              {alerts.length > 0 && !demoCount && dynamicAttackVectors.length === alerts.length &&
                (connections ? "Estimated peer locations and configured laptop location." : "All routes use reported endpoint coordinates.")}
            </>}
      </div>
    </Container>
  );
};
