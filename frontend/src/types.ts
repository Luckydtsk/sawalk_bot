export type PuzzleKind = "standart" | "contributor" | "graffiti" | "bereal";
export type PuzzleStatus = "none" | "pending" | "submitted" | "approved" | "rejected";

export interface Team {
  id: number;
  title: string;
  login: string;
  is_admin: boolean;
  is_active: boolean;
}

export interface PuzzleCard {
  number: number;
  kind: PuzzleKind;
  kind_label: string;
  status: PuzzleStatus;
  can_submit: boolean;
  has_hint: boolean;
  hint_available: boolean;
  weight: number;
}

export interface BerealState {
  round_id: number;
  condition: string;
  ends_at: string;
  remaining_seconds: number;
  submitted: boolean;
  reference_available: boolean;
}

export interface MeResponse {
  team: Team;
  announcement: { id: number; text: string; created_at: string } | null;
  bereal: BerealState | null;
  puzzles?: {
    standart: PuzzleCard[];
    contributor: PuzzleCard[];
    graffiti: PuzzleCard[];
  };
}

export interface ReviewItem {
  id: number;
  team_id: number;
  team_title: string;
  team_login: string;
  kind: PuzzleKind;
  kind_label: string;
  puzzle_number: number;
  answer_text: string | null;
  is_hint: boolean;
  photo_url: string;
  puzzle_text: string | null;
  correct_answer: string | null;
  reference_photo_url: string | null;
  bereal_reference_url: string | null;
  reviewed_by?: string;
  verdict?: string;
}

export interface LeaderboardCell {
  puzzle_number: number;
  points: number | null;
  status: PuzzleStatus;
  with_hint: boolean;
}

export interface LeaderboardRow {
  place: number;
  team_id: number;
  title: string;
  login?: string;
  standart?: LeaderboardCell[];
  contributor?: LeaderboardCell[];
  graffiti?: LeaderboardCell[];
  bereal?: LeaderboardCell[];
  total: number;
}
