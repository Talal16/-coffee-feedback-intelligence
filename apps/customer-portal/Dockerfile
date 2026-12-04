FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
ARG VITE_CFI_API_URL=http://localhost:8000/api/v1
ENV VITE_CFI_API_URL=$VITE_CFI_API_URL
ENV VITE_CFI_API_URL=$VITE_CFI_API_URL
RUN npm run build
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
