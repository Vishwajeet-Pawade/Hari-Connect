/**
 * HackFusion RAG MCP Server (TypeScript)
 *
 * This MCP server acts as the MEMORY & SEARCH layer.
 * Gemini LLM calls these tools — it never touches the 800 records directly.
 *
 * Tools exposed:
 *   1. search_similar_cases     — RAG: find top-k similar historical cases
 *   2. check_duplicate_cluster  — Duplicate: check if new complaint matches existing open tickets
 *   3. get_cluster_report       — Get all duplicate clusters for officer dashboard
 *   4. get_cluster_members      — Get all tickets in a specific cluster with full details
 *
 * Architecture:
 *   Gemini LLM → calls MCP tool → MCP calls FastAPI backend → returns structured result
 *   This means Gemini uses 0 embedding API calls for the 800-record scan.
 *   Rate limit is NEVER hit for indexing.
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
  Tool,
} from "@modelcontextprotocol/sdk/types.js";
import axios from "axios";

const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";
const MCP_SERVICE_TOKEN = (process.env.MCP_SERVICE_TOKEN || "").trim();

function getAuthHeaders(): Record<string, string> {
  return MCP_SERVICE_TOKEN ? { Authorization: `Bearer ${MCP_SERVICE_TOKEN}` } : {};
}

// ─── Tool Definitions ────────────────────────────────────────────────────────

const TOOLS: Tool[] = [
  {
    name: "search_similar_cases",
    description:
      "Search historical grievance database for cases semantically similar to a new complaint. " +
      "Returns top-k past cases with resolution precedents and similarity scores. " +
      "Use this before deciding how to handle a new complaint.",
    inputSchema: {
      type: "object",
      properties: {
        complaint_text: {
          type: "string",
          description: "The complaint text to search similar cases for",
        },
        language: {
          type: "string",
          enum: ["mr", "hi", "en"],
          description: "Language of the complaint: mr=Marathi, hi=Hindi, en=English",
        },
        n_results: {
          type: "number",
          description: "Number of similar cases to return (default: 5)",
          default: 5,
        },
      },
      required: ["complaint_text"],
    },
  },
  {
    name: "check_duplicate_cluster",
    description:
      "Check if a new complaint is a duplicate of existing open tickets in the same area. " +
      "Uses 3-factor scoring: semantic similarity (50%) + keyword overlap (30%) + time window (20%). " +
      "Returns suggested incident_group_id if duplicate found, null otherwise. " +
      "NEVER deletes or merges any records.",
    inputSchema: {
      type: "object",
      properties: {
        complaint_text: {
          type: "string",
          description: "The new complaint text",
        },
        taluka: {
          type: "string",
          description: "Geographic taluka/area of the complaint",
        },
        language: {
          type: "string",
          enum: ["mr", "hi", "en"],
          description: "Language of the complaint",
        },
      },
      required: ["complaint_text", "taluka"],
    },
  },
  {
    name: "get_cluster_report",
    description:
      "Get a report of all duplicate complaint clusters currently in the system. " +
      "Shows which complaints are grouped together, their languages, counts and breach risks. " +
      "Use this for the officer dashboard cluster panel.",
    inputSchema: {
      type: "object",
      properties: {
        min_count: {
          type: "number",
          description: "Only return clusters with at least this many tickets (default: 2)",
          default: 2,
        },
      },
    },
  },
  {
    name: "get_cluster_members",
    description:
      "Get all complaint tickets belonging to a specific incident cluster group. " +
      "Returns full details of each person's complaint including citizen name, " +
      "original complaint text in their language, location, status, and AI analysis. " +
      "Use this when officer clicks on a cluster to see all members.",
    inputSchema: {
      type: "object",
      properties: {
        incident_group_id: {
          type: "string",
          description: "The incident group ID (e.g. INC-GRV-LIVE-0001)",
        },
      },
      required: ["incident_group_id"],
    },
  },
  {
    name: "get_complaint_timeline",
    description:
      "Retrieve the complete chronological lifecycle milestone timeline for a complaint. " +
      "Shows registration, department routing, field actions, and status updates under the Maharashtra RTS Act 2015.",
    inputSchema: {
      type: "object",
      properties: {
        grievance_id: {
          type: "string",
          description: "Complaint reference number (e.g. GRV-LIVE-0001)",
        },
      },
      required: ["grievance_id"],
    },
  },
  {
    name: "get_complaint_tracking_details",
    description:
      "Retrieve full tracking status, statutory SLA resolution deadline, responsible department, " +
      "and formal acknowledgment receipt summary for any citizen complaint.",
    inputSchema: {
      type: "object",
      properties: {
        grievance_id: {
          type: "string",
          description: "Complaint reference number (e.g. GRV-LIVE-0001)",
        },
      },
      required: ["grievance_id"],
    },
  },
  {
    name: "validate_complaint_details",
    description:
      "Validate whether a drafted citizen grievance has all 5 mandatory details: " +
      "nature/category, taluka, locality/landmark, problem description, and citizen contact.",
    inputSchema: {
      type: "object",
      properties: {
        category_or_nature: { type: "string", description: "Category or problem type" },
        taluka: { type: "string", description: "Taluka name in Nanded" },
        locality: { type: "string", description: "Specific locality, village, or area" },
        description: { type: "string", description: "Detailed complaint problem text" },
        citizen_contact: { type: "string", description: "Citizen mobile number or masked identifier" },
      },
      required: ["category_or_nature", "taluka", "locality", "description"],
    },
  },
  {
    name: "register_confirmed_complaint",
    description:
      "Officially registers a citizen-confirmed complaint into the live district database. " +
      "Generates unique GRV-LIVE-XXXX ID, calculates statutory SLA, initiates lifecycle timeline, and creates receipt.",
    inputSchema: {
      type: "object",
      properties: {
        category_id: { type: "string", description: "Grievance category ID (e.g. C001)", default: "C001" },
        problem_type: { type: "string", description: "Brief issue title", default: "Civic Grievance" },
        description: { type: "string", description: "Full problem description in English" },
        original_text: { type: "string", description: "Original citizen statement in Marathi/Hindi/English" },
        taluka: { type: "string", description: "Taluka name" },
        locality: { type: "string", description: "Locality name" },
        landmark: { type: "string", description: "Nearby landmark" },
        priority: { type: "string", enum: ["LOW", "MEDIUM", "HIGH", "CRITICAL"], default: "MEDIUM" },
        citizen_name: { type: "string", description: "Citizen name" },
        citizen_contact: { type: "string", description: "Citizen mobile number" },
      },
      required: ["description", "taluka", "locality"],
    },
  },
];

// ─── Tool Handlers ────────────────────────────────────────────────────────────

async function handleSearchSimilarCases(args: {
  complaint_text: string;
  language?: string;
  n_results?: number;
}): Promise<string> {
  try {
    const response = await axios.post(`${BACKEND_URL}/api/mcp/search-similar`, {
      complaint_text: args.complaint_text,
      language: args.language || "en",
      n_results: args.n_results || 5,
    });

    const cases = response.data.similar_cases || [];

    if (cases.length === 0) {
      return JSON.stringify({
        found: false,
        message: "No similar historical cases found",
        similar_cases: [],
      });
    }

    return JSON.stringify({
      found: true,
      count: cases.length,
      similar_cases: cases.map((c: any) => ({
        grievance_id: c.grievance_id,
        similarity_score: c.similarity,
        similarity_label: c.evidence_label,
        category: c.category,
        subcategory: c.subcategory,
        taluka: c.taluka,
        resolution: c.resolution_text,
        resolution_actor: c.resolution_actor,
        status: c.status,
        sla_days: c.sla_days,
        complaint_preview: (c.text || "").substring(0, 150),
      })),
      summary: `Found ${cases.length} similar past cases. ` +
        `Highest match: ${cases[0]?.evidence_label} (${cases[0]?.similarity})`,
    });
  } catch (error: any) {
    return JSON.stringify({
      error: true,
      message: `Search failed: ${error.message}`,
      similar_cases: [],
    });
  }
}

async function handleCheckDuplicateCluster(args: {
  complaint_text: string;
  taluka: string;
  language?: string;
}): Promise<string> {
  try {
    const response = await axios.post(`${BACKEND_URL}/api/mcp/check-duplicate`, {
      complaint_text: args.complaint_text,
      taluka: args.taluka,
      language: args.language || "en",
    });

    const result = response.data;
    const targetGroup = result.incident_group_id || result.suggested_incident_id;

    if (result.is_duplicate && targetGroup) {
      return JSON.stringify({
        is_duplicate: true,
        decision_type: result.decision_type || "AUTOMATIC_MERGE",
        incident_group_id: targetGroup,
        composite_score: result.composite_score || result.confidence,
        confidence: result.confidence || result.composite_score,
        matched_ticket_id: result.matched_ticket_id,
        evidence: result.evidence || {},
        message: `This complaint matches existing incident in ${args.taluka}. ` +
          `Target group: ${targetGroup} (${result.decision_type || 'AUTOMATIC_MERGE'}). ` +
          `Confidence: ${result.confidence || result.composite_score}. ` +
          `${result.reason || ''}`,
      });
    }

    return JSON.stringify({
      is_duplicate: false,
      incident_group_id: null,
      message: "No duplicate found. This appears to be a new unique complaint.",
    });
  } catch (error: any) {
    return JSON.stringify({
      error: true,
      is_duplicate: false,
      message: `Duplicate check failed: ${error.message}`,
    });
  }
}

async function handleGetClusterReport(args: { min_count?: number }): Promise<string> {
  try {
    const response = await axios.get(`${BACKEND_URL}/api/mcp/cluster-report`, {
      params: { min_count: args.min_count || 2 },
      headers: getAuthHeaders(),
    });

    const clusters = response.data.clusters || [];

    if (clusters.length === 0) {
      return JSON.stringify({
        total_clusters: 0,
        message: "No duplicate clusters found in the system",
        clusters: [],
      });
    }

    return JSON.stringify({
      total_clusters: clusters.length,
      total_grouped_tickets: clusters.reduce((s: number, c: any) => s + c.count, 0),
      clusters: clusters.map((c: any) => ({
        incident_group_id: c.incident_group_id,
        complaint_count: c.count,
        category: c.category,
        taluka: c.taluka,
        languages_detected: c.languages || [],
        has_breach_risk: c.any_breach_risk,
        highest_priority: c.highest_priority,
        ticket_ids: c.ticket_ids,
      })),
    });
  } catch (error: any) {
    return JSON.stringify({
      error: true,
      message: `Cluster report failed: ${error.message}`,
      clusters: [],
    });
  }
}

async function handleGetClusterMembers(args: {
  incident_group_id: string;
}): Promise<string> {
  try {
    const response = await axios.get(
      `${BACKEND_URL}/api/mcp/cluster-members/${encodeURIComponent(args.incident_group_id)}`,
      { headers: getAuthHeaders() }
    );

    const rawMembers = response.data.members || [];
    // Exclude sensitive and identity_hiding tickets
    const members = rawMembers.filter(
      (m: any) => !m.sensitive && !m.identity_hiding && m.policy_gate_status !== "HUMAN_REVIEW_REQUIRED" && m.policy_gate !== "HUMAN_REVIEW_REQUIRED"
    );

    if (members.length === 0) {
      return JSON.stringify({
        incident_group_id: args.incident_group_id,
        count: 0,
        message: "No tickets found in this cluster",
        members: [],
      });
    }

    // Detect languages from member data
    const languages = [...new Set(members.map((m: any) => m.language || "en"))];

    return JSON.stringify({
      incident_group_id: args.incident_group_id,
      count: members.length,
      languages_in_cluster: languages,
      members: members.map((m: any) => ({
        grievance_id: m.grievance_id,
        language: m.language || "en",
        original_complaint: m.complaint_text,
        ai_english_summary: m.ai_summary,
        category: m.category,
        subcategory: m.subcategory,
        location_taluka: m.broad_location_taluka,
        location_locality: m.broad_location_locality,
        submitted_at: m.submission_date,
        status: m.status,
        priority: m.priority,
        sentiment: m.sentiment,
        ai_confidence: m.ai_confidence,
        policy_gate: m.policy_gate_status,
        sla_due_date: m.sla_due_date,
        sla_breach_risk: m.sla_breach_risk,
        dispute_count: m.dispute_count,
      })),
    });
  } catch (error: any) {
    return JSON.stringify({
      error: true,
      message: `Get cluster members failed: ${error.message}`,
      members: [],
    });
  }
}

async function handleGetComplaintTimeline(args: { grievance_id: string }): Promise<string> {
  try {
    const res = await axios.get(`${BACKEND_URL}/api/mcp/complaints/${encodeURIComponent(args.grievance_id)}/timeline`);
    return JSON.stringify({
      grievance_id: args.grievance_id,
      timeline: res.data,
      total_events: Array.isArray(res.data) ? res.data.length : 0
    });
  } catch (error: any) {
    return JSON.stringify({ error: true, message: `Timeline retrieval failed: ${error.message}` });
  }
}

async function handleGetComplaintTrackingDetails(args: { grievance_id: string }): Promise<string> {
  try {
    const res = await axios.get(`${BACKEND_URL}/api/mcp/complaints/${encodeURIComponent(args.grievance_id)}/tracking`);
    return JSON.stringify(res.data);
  } catch (error: any) {
    return JSON.stringify({ error: true, message: `Tracking retrieval failed: ${error.message}` });
  }
}

async function handleValidateComplaintDetails(args: any): Promise<string> {
  try {
    const res = await axios.post(`${BACKEND_URL}/api/mcp/validate-complaint`, args);
    return JSON.stringify(res.data);
  } catch (error: any) {
    return JSON.stringify({ error: true, message: `Complaint validation failed: ${error.message}` });
  }
}

async function handleRegisterConfirmedComplaint(args: any): Promise<string> {
  try {
    const res = await axios.post(`${BACKEND_URL}/api/mcp/register-complaint`, args, {
      headers: getAuthHeaders(),
    });
    return JSON.stringify(res.data);
  } catch (error: any) {
    return JSON.stringify({ error: true, message: `Registration failed: ${error.message}` });
  }
}

// ─── Server Setup ─────────────────────────────────────────────────────────────

const server = new Server(
  { name: "hackfusion-rag-mcp", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: TOOLS,
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  let result: string;

  switch (name) {
    case "search_similar_cases":
      result = await handleSearchSimilarCases(args as any);
      break;
    case "check_duplicate_cluster":
      result = await handleCheckDuplicateCluster(args as any);
      break;
    case "get_cluster_report":
      result = await handleGetClusterReport(args as any);
      break;
    case "get_cluster_members":
      result = await handleGetClusterMembers(args as any);
      break;
    case "get_complaint_timeline":
      result = await handleGetComplaintTimeline(args as any);
      break;
    case "get_complaint_tracking_details":
      result = await handleGetComplaintTrackingDetails(args as any);
      break;
    case "validate_complaint_details":
      result = await handleValidateComplaintDetails(args as any);
      break;
    case "register_confirmed_complaint":
      result = await handleRegisterConfirmedComplaint(args as any);
      break;
    default:
      result = JSON.stringify({ error: true, message: `Unknown tool: ${name}` });
  }

  return {
    content: [{ type: "text", text: result }],
  };
});

// ─── Start ────────────────────────────────────────────────────────────────────

async function main() {
  console.error("[MCP] HackFusion RAG MCP Server starting...");
  console.error(`[MCP] Backend URL: ${BACKEND_URL}`);
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("[MCP] Server running on stdio");
}

main().catch((err) => {
  console.error("[MCP] Fatal error:", err);
  process.exit(1);
});