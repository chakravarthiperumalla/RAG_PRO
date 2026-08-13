import { apiClient } from './api';
import type { DashboardSummary } from '../types/api';

export const dashboardService = {
  async get(): Promise<DashboardSummary> {
    const { data } = await apiClient.get<DashboardSummary>('/dashboard');
    return data;
  },
};
