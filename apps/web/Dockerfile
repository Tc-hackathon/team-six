# Image de production du front. Build : docker build -t recrutement-web apps/web
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
# API_UPSTREAM : adresse de l'API vue depuis le conteneur (ex. http://api:8000).
ENV API_UPSTREAM=http://api:8000
COPY deploy/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
