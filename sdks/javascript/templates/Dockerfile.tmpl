FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json sdk.tgz tsconfig.json ./
RUN npm ci
COPY src/ src/
RUN npm run build && npm prune --omit=dev

FROM alpine:3.24
RUN apk add --no-cache nodejs icu-data-full
WORKDIR /app
COPY --from=build /app/package.json ./
COPY --from=build /app/node_modules node_modules/
COPY --from=build /app/dist dist/
USER 65534:65534
EXPOSE 8080
CMD ["node", "dist/src/index.js"]
