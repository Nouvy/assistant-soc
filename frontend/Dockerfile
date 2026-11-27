# Interface React compilée puis servie par nginx, qui relaie l'API.
FROM node:22-alpine AS build
WORKDIR /app
# Dépendances d'abord : la couche est réutilisée tant que le lockfile ne change pas.
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
