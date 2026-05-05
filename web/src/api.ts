export interface Parcel {
  id: string;
  state: string;
  updatedAt: number;
  depot?: string;
}

export async function fetchParcel(base: string, id: string): Promise<Parcel> {
  const response = await fetch(`${base}/parcels/${encodeURIComponent(id)}`);
  if (!response.ok) {
    throw new Error(`lookup failed: ${response.status}`);
  }
  return response.json();
}

export function describe(parcel: Parcel): string {
  return `${parcel.id} is ${parcel.state.replace(/_/g, " ")}`;
}
