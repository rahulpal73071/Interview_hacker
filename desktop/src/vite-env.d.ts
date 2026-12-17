/// <reference types="vite/client" />

import type { InterviewPilotBridge } from "../electron/preload";

declare global {
  interface Window {
    interviewPilot?: InterviewPilotBridge;
  }
}
