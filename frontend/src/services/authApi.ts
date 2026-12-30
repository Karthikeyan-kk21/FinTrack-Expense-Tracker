import { api } from './api';
import {
  ApiResponse,
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  UpdateProfilePayload,
  User,
} from '../types';

export const authApi = {
  register: async (payload: RegisterPayload): Promise<AuthResponse> => {
    const res = await api.post<ApiResponse<AuthResponse>>('/auth/register', payload);
    return res.data.data;
  },

  login: async (payload: LoginPayload): Promise<AuthResponse> => {
    const res = await api.post<ApiResponse<AuthResponse>>('/auth/login', payload);
    return res.data.data;
  },

  logout: async (): Promise<void> => {
    await api.post('/auth/logout');
  },

  getMe: async (): Promise<User> => {
    const res = await api.get<ApiResponse<{ user: User }>>('/auth/me');
    return res.data.data.user;
  },

  updateProfile: async (payload: UpdateProfilePayload): Promise<{ user: User; token?: string }> => {
    const res = await api.put<ApiResponse<{ user: User; token?: string }>>('/auth/profile', payload);
    return res.data.data;
  },

  forgotPassword: async (payload: { email: string }): Promise<{ message: string }> => {
    const res = await api.post<ApiResponse<{ message: string }>>('/auth/forgot-password', payload);
    return res.data.data;
  },

  resetPassword: async (payload: { token: string; new_password: string }): Promise<{ message: string }> => {
    const res = await api.post<ApiResponse<{ message: string }>>('/auth/reset-password', payload);
    return res.data.data;
  },
};
