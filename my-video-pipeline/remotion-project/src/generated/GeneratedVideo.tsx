import React from 'react';
import {Sequence} from 'remotion';
import {useCurrentFrame} from 'remotion';
import {GeneratedComp, GeneratedVideoProps, VisualScene} from '../GeneratedComp';

export const generatedVideoProps: GeneratedVideoProps = {
  "title": "Monolithic vs microservices architecture: trade-offs, drawbacks, and use cases",
  "subtitle": "",
  "accentColor": "#6366f1",
  "aspectRatio": "9:16",
  "scenes": [
    {
      "title": "Choosing Your Software Foundation",
      "narration": "Is your software a massive single block or a swarm of independent parts?",
      "visualType": "hook",
      "labels": [
        "Solid Cube",
        "Floating Bricks",
        "System Architecture"
      ],
      "values": [],
      "hookText": "Monolith vs Microservices",
      "visualCue": "A solid stone cube morphing into many small, colorful, floating digital bricks.",
      "audioFile": "audio/scene-1.mp3",
      "fromFrame": 0,
      "durationInFrames": 118,
      "motion": "slide-right",
      "effect": "ripple",
      "illustration": [
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "cx": 569.0,
          "cy": 470.0,
          "r": 126.0
        },
        {
          "type": "ellipse",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 4.0,
          "opacity": 0.9,
          "cx": 569.0,
          "cy": 470.0,
          "rx": 201.0,
          "ry": 278.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 569.0,
          "y1": 470.0,
          "x2": 832.0,
          "y2": 656.0
        },
        {
          "type": "circle",
          "fill": "secondary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 832.0,
          "cy": 656.0,
          "r": 51.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "tertiary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 569.0,
          "y1": 470.0,
          "x2": 515.0,
          "y2": 801.0
        },
        {
          "type": "rect",
          "fill": "tertiary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 480.0,
          "y": 766.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "quaternary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 569.0,
          "y1": 470.0,
          "x2": 291.0,
          "y2": 309.0
        },
        {
          "type": "circle",
          "fill": "quaternary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 291.0,
          "cy": 309.0,
          "r": 44.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "accent",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 569.0,
          "y1": 470.0,
          "x2": 599.0,
          "y2": 135.0
        },
        {
          "type": "rect",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 564.0,
          "y": 100.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        }
      ]
    },
    {
      "title": "The Monolithic Approach",
      "narration": "Monoliths pack everything into one codebase, making them simple to build for small startup teams.",
      "visualType": "comparison",
      "labels": [
        "Single Codebase",
        "Tight Coupling",
        "Fast Deployment",
        "High Simplicity"
      ],
      "values": [],
      "hookText": "",
      "visualCue": "",
      "audioFile": "audio/scene-2.mp3",
      "fromFrame": 118,
      "durationInFrames": 161,
      "motion": "zoom",
      "effect": "bokeh",
      "illustration": [
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "cx": 553.0,
          "cy": 501.0,
          "r": 127.0
        },
        {
          "type": "ellipse",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 4.0,
          "opacity": 0.9,
          "cx": 553.0,
          "cy": 501.0,
          "rx": 243.0,
          "ry": 258.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 553.0,
          "y1": 501.0,
          "x2": 850.0,
          "y2": 617.0
        },
        {
          "type": "rect",
          "fill": "secondary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 815.0,
          "y": 582.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "tertiary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 553.0,
          "y1": 501.0,
          "x2": 346.0,
          "y2": 757.0
        },
        {
          "type": "circle",
          "fill": "tertiary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 346.0,
          "cy": 757.0,
          "r": 44.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "quaternary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 553.0,
          "y1": 501.0,
          "x2": 237.0,
          "y2": 477.0
        },
        {
          "type": "rect",
          "fill": "quaternary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 202.0,
          "y": 442.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "accent",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 553.0,
          "y1": 501.0,
          "x2": 732.0,
          "y2": 223.0
        },
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 732.0,
          "cy": 223.0,
          "r": 44.0
        }
      ]
    },
    {
      "title": "The Microservices Shift",
      "narration": "Microservices break systems into small, independent services, allowing teams to scale and update parts individually.",
      "visualType": "network",
      "labels": [
        "Independent Services",
        "API Communication",
        "Scalability",
        "Complexity"
      ],
      "values": [],
      "hookText": "",
      "visualCue": "",
      "audioFile": "audio/scene-3.mp3",
      "fromFrame": 279,
      "durationInFrames": 198,
      "motion": "float",
      "effect": "orbit",
      "illustration": [
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "cx": 474.0,
          "cy": 430.0,
          "r": 107.0
        },
        {
          "type": "ellipse",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 4.0,
          "opacity": 0.9,
          "cx": 474.0,
          "cy": 430.0,
          "rx": 212.0,
          "ry": 279.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 474.0,
          "y1": 430.0,
          "x2": 764.0,
          "y2": 498.0
        },
        {
          "type": "circle",
          "fill": "secondary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 764.0,
          "cy": 498.0,
          "r": 35.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "tertiary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 474.0,
          "y1": 430.0,
          "x2": 296.0,
          "y2": 684.0
        },
        {
          "type": "rect",
          "fill": "tertiary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 261.0,
          "y": 649.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "quaternary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 474.0,
          "y1": 430.0,
          "x2": 226.0,
          "y2": 256.0
        },
        {
          "type": "circle",
          "fill": "quaternary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 226.0,
          "cy": 256.0,
          "r": 37.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "accent",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 474.0,
          "y1": 430.0,
          "x2": 707.0,
          "y2": 233.0
        },
        {
          "type": "rect",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 672.0,
          "y": 198.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        }
      ]
    },
    {
      "title": "Comparing The Trade-offs",
      "narration": "Choose monoliths for speed, but adopt microservices when you need massive scale and distributed team agility.",
      "visualType": "chart",
      "labels": [
        "Development Speed",
        "Operational Complexity",
        "Scalability"
      ],
      "values": [
        85,
        20,
        45
      ],
      "hookText": "",
      "visualCue": "",
      "audioFile": "audio/scene-4.mp3",
      "fromFrame": 477,
      "durationInFrames": 172,
      "motion": "rise",
      "effect": "particles",
      "illustration": [
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "cx": 564.0,
          "cy": 470.0,
          "r": 107.0
        },
        {
          "type": "ellipse",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 4.0,
          "opacity": 0.9,
          "cx": 564.0,
          "cy": 470.0,
          "rx": 216.0,
          "ry": 247.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 564.0,
          "y1": 470.0,
          "x2": 759.0,
          "y2": 709.0
        },
        {
          "type": "rect",
          "fill": "secondary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 724.0,
          "y": 674.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "tertiary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 564.0,
          "y1": 470.0,
          "x2": 388.0,
          "y2": 725.0
        },
        {
          "type": "circle",
          "fill": "tertiary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 388.0,
          "cy": 725.0,
          "r": 39.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "quaternary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 564.0,
          "y1": 470.0,
          "x2": 331.0,
          "y2": 273.0
        },
        {
          "type": "rect",
          "fill": "quaternary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 296.0,
          "y": 238.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "accent",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 564.0,
          "y1": 470.0,
          "x2": 647.0,
          "y2": 166.0
        },
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 647.0,
          "cy": 166.0,
          "r": 51.0
        }
      ]
    },
    {
      "title": "Pick Your Path Wisely",
      "narration": "Start simple with a monolith and evolve into microservices only when your business complexity demands it.",
      "visualType": "closing",
      "labels": [
        "Start Small",
        "Scale Later",
        "Right Architecture"
      ],
      "values": [],
      "hookText": "",
      "visualCue": "",
      "audioFile": "audio/scene-5.mp3",
      "fromFrame": 649,
      "durationInFrames": 154,
      "motion": "slide-left",
      "effect": "glow",
      "illustration": [
        {
          "type": "circle",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "cx": 498.0,
          "cy": 541.0,
          "r": 136.0
        },
        {
          "type": "ellipse",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 4.0,
          "opacity": 0.9,
          "cx": 498.0,
          "cy": 541.0,
          "rx": 228.0,
          "ry": 288.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "secondary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 498.0,
          "y1": 541.0,
          "x2": 789.0,
          "y2": 697.0
        },
        {
          "type": "circle",
          "fill": "secondary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 789.0,
          "cy": 697.0,
          "r": 37.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "tertiary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 498.0,
          "y1": 541.0,
          "x2": 432.0,
          "y2": 880.0
        },
        {
          "type": "rect",
          "fill": "tertiary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 397.0,
          "y": 845.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "quaternary",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 498.0,
          "y1": 541.0,
          "x2": 185.0,
          "y2": 443.0
        },
        {
          "type": "circle",
          "fill": "quaternary",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "cx": 185.0,
          "cy": 443.0,
          "r": 47.0
        },
        {
          "type": "line",
          "fill": "none",
          "stroke": "accent",
          "strokeWidth": 5.0,
          "opacity": 0.9,
          "x1": 498.0,
          "y1": 541.0,
          "x2": 741.0,
          "y2": 310.0
        },
        {
          "type": "rect",
          "fill": "accent",
          "stroke": "white",
          "strokeWidth": 3.0,
          "opacity": 0.9,
          "x": 706.0,
          "y": 275.0,
          "width": 70.0,
          "height": 70.0,
          "rx": 14.0
        }
      ]
    }
  ],
  "audio": {
    "bgmVolume": 0.12,
    "sfxVolume": 0.35
  },
  "visualSeed": 3332958233,
  "visualStyle": "ember",
  "visualPalette": [
    "#6e85ed",
    "#bb89f0",
    "#eeca77",
    "#96f292"
  ]
};
export const generatedDurationInFrames = 803;

const SceneIllustration0: React.FC<{palette: string[]; frame: number}> = ({palette, frame}) => (
  <svg viewBox="0 0 1000 1000" role="img" style={{width: '100%', height: '100%', overflow: 'visible'}}>
    <g transform={`translate(500 500) scale(${1 + Math.sin(frame / 36 + 0) * 0.018}) translate(-500 -500)`} strokeLinecap="round" strokeLinejoin="round">
      <circle cx={569.0} cy={470.0} r={126.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={5.0} opacity={0.9} />
      <ellipse cx={569.0} cy={470.0} rx={201.0} ry={278.0} fill={'none'} stroke={palette[1]} strokeWidth={4.0} opacity={0.9} />
      <line x1={569.0} y1={470.0} x2={832.0} y2={656.0} fill={'none'} stroke={palette[1]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={832.0} cy={656.0} r={51.0} fill={palette[1]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={569.0} y1={470.0} x2={515.0} y2={801.0} fill={'none'} stroke={palette[2]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={480.0} y={766.0} width={70.0} height={70.0} fill={palette[2]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={569.0} y1={470.0} x2={291.0} y2={309.0} fill={'none'} stroke={palette[3]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={291.0} cy={309.0} r={44.0} fill={palette[3]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={569.0} y1={470.0} x2={599.0} y2={135.0} fill={'none'} stroke={palette[0]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={564.0} y={100.0} width={70.0} height={70.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
    </g>
  </svg>
);

const SceneIllustration1: React.FC<{palette: string[]; frame: number}> = ({palette, frame}) => (
  <svg viewBox="0 0 1000 1000" role="img" style={{width: '100%', height: '100%', overflow: 'visible'}}>
    <g transform={`translate(500 500) scale(${1 + Math.sin(frame / 36 + 1) * 0.018}) translate(-500 -500)`} strokeLinecap="round" strokeLinejoin="round">
      <circle cx={553.0} cy={501.0} r={127.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={5.0} opacity={0.9} />
      <ellipse cx={553.0} cy={501.0} rx={243.0} ry={258.0} fill={'none'} stroke={palette[1]} strokeWidth={4.0} opacity={0.9} />
      <line x1={553.0} y1={501.0} x2={850.0} y2={617.0} fill={'none'} stroke={palette[1]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={815.0} y={582.0} width={70.0} height={70.0} fill={palette[1]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={553.0} y1={501.0} x2={346.0} y2={757.0} fill={'none'} stroke={palette[2]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={346.0} cy={757.0} r={44.0} fill={palette[2]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={553.0} y1={501.0} x2={237.0} y2={477.0} fill={'none'} stroke={palette[3]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={202.0} y={442.0} width={70.0} height={70.0} fill={palette[3]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={553.0} y1={501.0} x2={732.0} y2={223.0} fill={'none'} stroke={palette[0]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={732.0} cy={223.0} r={44.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
    </g>
  </svg>
);

const SceneIllustration2: React.FC<{palette: string[]; frame: number}> = ({palette, frame}) => (
  <svg viewBox="0 0 1000 1000" role="img" style={{width: '100%', height: '100%', overflow: 'visible'}}>
    <g transform={`translate(500 500) scale(${1 + Math.sin(frame / 36 + 2) * 0.018}) translate(-500 -500)`} strokeLinecap="round" strokeLinejoin="round">
      <circle cx={474.0} cy={430.0} r={107.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={5.0} opacity={0.9} />
      <ellipse cx={474.0} cy={430.0} rx={212.0} ry={279.0} fill={'none'} stroke={palette[1]} strokeWidth={4.0} opacity={0.9} />
      <line x1={474.0} y1={430.0} x2={764.0} y2={498.0} fill={'none'} stroke={palette[1]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={764.0} cy={498.0} r={35.0} fill={palette[1]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={474.0} y1={430.0} x2={296.0} y2={684.0} fill={'none'} stroke={palette[2]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={261.0} y={649.0} width={70.0} height={70.0} fill={palette[2]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={474.0} y1={430.0} x2={226.0} y2={256.0} fill={'none'} stroke={palette[3]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={226.0} cy={256.0} r={37.0} fill={palette[3]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={474.0} y1={430.0} x2={707.0} y2={233.0} fill={'none'} stroke={palette[0]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={672.0} y={198.0} width={70.0} height={70.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
    </g>
  </svg>
);

const SceneIllustration3: React.FC<{palette: string[]; frame: number}> = ({palette, frame}) => (
  <svg viewBox="0 0 1000 1000" role="img" style={{width: '100%', height: '100%', overflow: 'visible'}}>
    <g transform={`translate(500 500) scale(${1 + Math.sin(frame / 36 + 3) * 0.018}) translate(-500 -500)`} strokeLinecap="round" strokeLinejoin="round">
      <circle cx={564.0} cy={470.0} r={107.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={5.0} opacity={0.9} />
      <ellipse cx={564.0} cy={470.0} rx={216.0} ry={247.0} fill={'none'} stroke={palette[1]} strokeWidth={4.0} opacity={0.9} />
      <line x1={564.0} y1={470.0} x2={759.0} y2={709.0} fill={'none'} stroke={palette[1]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={724.0} y={674.0} width={70.0} height={70.0} fill={palette[1]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={564.0} y1={470.0} x2={388.0} y2={725.0} fill={'none'} stroke={palette[2]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={388.0} cy={725.0} r={39.0} fill={palette[2]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={564.0} y1={470.0} x2={331.0} y2={273.0} fill={'none'} stroke={palette[3]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={296.0} y={238.0} width={70.0} height={70.0} fill={palette[3]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={564.0} y1={470.0} x2={647.0} y2={166.0} fill={'none'} stroke={palette[0]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={647.0} cy={166.0} r={51.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
    </g>
  </svg>
);

const SceneIllustration4: React.FC<{palette: string[]; frame: number}> = ({palette, frame}) => (
  <svg viewBox="0 0 1000 1000" role="img" style={{width: '100%', height: '100%', overflow: 'visible'}}>
    <g transform={`translate(500 500) scale(${1 + Math.sin(frame / 36 + 4) * 0.018}) translate(-500 -500)`} strokeLinecap="round" strokeLinejoin="round">
      <circle cx={498.0} cy={541.0} r={136.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={5.0} opacity={0.9} />
      <ellipse cx={498.0} cy={541.0} rx={228.0} ry={288.0} fill={'none'} stroke={palette[1]} strokeWidth={4.0} opacity={0.9} />
      <line x1={498.0} y1={541.0} x2={789.0} y2={697.0} fill={'none'} stroke={palette[1]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={789.0} cy={697.0} r={37.0} fill={palette[1]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={498.0} y1={541.0} x2={432.0} y2={880.0} fill={'none'} stroke={palette[2]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={397.0} y={845.0} width={70.0} height={70.0} fill={palette[2]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={498.0} y1={541.0} x2={185.0} y2={443.0} fill={'none'} stroke={palette[3]} strokeWidth={5.0} opacity={0.9} />
      <circle cx={185.0} cy={443.0} r={47.0} fill={palette[3]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
      <line x1={498.0} y1={541.0} x2={741.0} y2={310.0} fill={'none'} stroke={palette[0]} strokeWidth={5.0} opacity={0.9} />
      <rect rx={14.0} x={706.0} y={275.0} width={70.0} height={70.0} fill={palette[0]} stroke={'#ffffff'} strokeWidth={3.0} opacity={0.9} />
    </g>
  </svg>
);

const SceneLayerContent: React.FC<GeneratedVideoProps> = ({scenes, visualStyle, visualPalette, visualSeed}) => {
  const frameForIllustration = useCurrentFrame();
  return (
    <>
    <Sequence key={`scene-${scenes[0].fromFrame}`} from={scenes[0].fromFrame} durationInFrames={scenes[0].durationInFrames}>
      <VisualScene scene={scenes[0]} sceneIndex={0} visualStyle={visualStyle} visualPalette={visualPalette} visualSeed={visualSeed} artwork={<SceneIllustration0 palette={visualPalette} frame={frameForIllustration} />} />
    </Sequence>
    <Sequence key={`scene-${scenes[1].fromFrame}`} from={scenes[1].fromFrame} durationInFrames={scenes[1].durationInFrames}>
      <VisualScene scene={scenes[1]} sceneIndex={1} visualStyle={visualStyle} visualPalette={visualPalette} visualSeed={visualSeed} artwork={<SceneIllustration1 palette={visualPalette} frame={frameForIllustration} />} />
    </Sequence>
    <Sequence key={`scene-${scenes[2].fromFrame}`} from={scenes[2].fromFrame} durationInFrames={scenes[2].durationInFrames}>
      <VisualScene scene={scenes[2]} sceneIndex={2} visualStyle={visualStyle} visualPalette={visualPalette} visualSeed={visualSeed} artwork={<SceneIllustration2 palette={visualPalette} frame={frameForIllustration} />} />
    </Sequence>
    <Sequence key={`scene-${scenes[3].fromFrame}`} from={scenes[3].fromFrame} durationInFrames={scenes[3].durationInFrames}>
      <VisualScene scene={scenes[3]} sceneIndex={3} visualStyle={visualStyle} visualPalette={visualPalette} visualSeed={visualSeed} artwork={<SceneIllustration3 palette={visualPalette} frame={frameForIllustration} />} />
    </Sequence>
    <Sequence key={`scene-${scenes[4].fromFrame}`} from={scenes[4].fromFrame} durationInFrames={scenes[4].durationInFrames}>
      <VisualScene scene={scenes[4]} sceneIndex={4} visualStyle={visualStyle} visualPalette={visualPalette} visualSeed={visualSeed} artwork={<SceneIllustration4 palette={visualPalette} frame={frameForIllustration} />} />
    </Sequence>
    </>
  );
};

const GeneratedSceneLayer: React.FC<GeneratedVideoProps> = (props) => (
  <SceneLayerContent {...props} />
);

export const GeneratedVideo: React.FC<GeneratedVideoProps> = (props) => (
  <GeneratedComp {...props} sceneLayer={<GeneratedSceneLayer {...props} />} />
);
