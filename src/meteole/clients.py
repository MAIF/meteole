"""API client classes"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

import requests
from requests import Response, Session

from meteole.errors import GenericMeteofranceApiError, MissingDataError

logger = logging.getLogger(__name__)


class HttpStatus(int, Enum):
    """Http status codes"""

    OK = 200
    FILE_SENT = 201
    REQUEST_ACCEPTED = 202
    ORDER_NOT_READY = 204
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    TOO_MANY_REQUESTS = 429
    INTERNAL_ERROR = 500
    BAD_GATEWAY = 502
    UNAVAILABLE = 503
    GATEWAY_TIMEOUT = 504


class BaseClient(ABC):
    """(Abstract)

    Base class for weather forecast provider clients.
    """

    @abstractmethod
    def get(self, path: str, *, params: dict[str, Any] | None = None, max_retries: int = 5) -> Response:
        """Retrieve some data with retry capability.

        Args:
            path: Path to a resource.
            params: The query parameters of the request.
            max_retries: The maximum number of retry attempts in case of failure.

        Returns:
            The response returned by the API.
        """
        raise NotImplementedError


class MeteoFranceClient(BaseClient):
    """A client for interacting with the Meteo France API.

    This class handles the connection setup and token refreshment required for
    authenticating and making requests to the Meteo France API.
    """

    # Class constants
    TOKEN_URL: str = "https://portail-api.meteofrance.fr/token"  # noqa: S105
    GET_TOKEN_TIMEOUT_SEC: int = 10
    INVALID_JWT_ERROR_CODE: str = "900901"
    RETRY_DELAY_SEC: int = 10

    def __init__(
        self,
        *,
        token: str | None = None,
        api_base_url: str = "https://public-api.meteofrance.fr/public/",  # need it as an argument since PIAF model has a different base URL
        api_key: str | None = None,
        application_id: str | None = None,
        certs_path: Path | None = None,
    ) -> None:
        """
        Initialize attributes.

        Args:
            token: The authentication token for accessing the API.
            api_key: The API key for accessing the Meteo France API.
            application_id: The application ID used for identification.
            certs_path: The path to a file or directory of trusted CA certificates for SSL verification.
        """
        self._api_base_url = api_base_url
        self._token = token
        self._api_key = api_key
        self._application_id = application_id
        self._verify: str | None = str(certs_path) if certs_path is not None else None

        self._session = Session()

        self._token_expired: bool = False

        # Initialize the requests session object
        self._connect()

    def get(self, path: str, *, params: dict[str, Any] | None = None, max_retries: int = 5) -> Response:
        """
        Make a GET request to the API with optional retries.

        Args:
            path: Path to a resource.
            params: The query parameters of the request.
            max_retries: The maximum number of retry attempts in case of failure.

        Returns:
            The response returned by the API.
        """
        url: str = self._api_base_url + path
        attempt: int = 0
        logger.debug(f"GET {url}")

        while attempt < max_retries:
            # HTTP GET request
            try:
                resp: Response = self._session.get(url, params=params, verify=self._verify)

                if (
                    resp.status_code == HttpStatus.OK
                    or resp.status_code == HttpStatus.REQUEST_ACCEPTED
                    or resp.status_code == HttpStatus.FILE_SENT
                ):
                    logger.debug("Successful request")
                    return resp

                elif resp.status_code == HttpStatus.ORDER_NOT_READY:
                    # Asynchronous orders (e.g. DPClim): the file is still being produced.
                    # Let the caller decide how long to keep polling.
                    logger.debug("Order not ready yet")
                    return resp

                elif self._is_token_expired(resp):
                    logger.info("Token expired, requesting a new one")

                    # Refresh the cached token
                    self._token = self._get_token()

                    # Reconnect with the new token
                    self._connect()

                elif resp.status_code == HttpStatus.FORBIDDEN:
                    logger.error("Access forbidden")
                    raise GenericMeteofranceApiError(resp.text, status_code=resp.status_code)

                elif resp.status_code == HttpStatus.BAD_REQUEST:
                    logger.error("Parameter error")
                    raise GenericMeteofranceApiError(resp.text, status_code=resp.status_code)

                elif resp.status_code == HttpStatus.NOT_FOUND:
                    logger.error("Missing data")
                    raise MissingDataError(resp.text, status_code=resp.status_code)

                elif resp.status_code == HttpStatus.TOO_MANY_REQUESTS:
                    logger.warning("Too many requests")

                elif resp.status_code == HttpStatus.INTERNAL_ERROR and self._is_order_production_failure(resp):
                    # Deterministic failure of an asynchronous order: retrying will not help.
                    logger.error("Order production failed")
                    raise MissingDataError(resp.text, status_code=resp.status_code)

                elif resp.status_code == HttpStatus.INTERNAL_ERROR:
                    logger.warning(f"Internal server error: {resp.text}")

                elif (
                    resp.status_code == HttpStatus.BAD_GATEWAY
                    or resp.status_code == HttpStatus.UNAVAILABLE
                    or resp.status_code == HttpStatus.GATEWAY_TIMEOUT
                ):
                    logger.error(f"Service not available: error {resp.status_code}")

            except requests.exceptions.ConnectionError as e:
                logger.warning(f"Connection error : {e}.")
                resp = requests.Response()
                resp.status_code = 0

            # Wait before retrying
            attempt += 1
            if resp.status_code == HttpStatus.TOO_MANY_REQUESTS:
                try:
                    next_access_time = resp.json().get("nextAccessTime")
                    next_access_time_dt = datetime.strptime(next_access_time, "%Y-%b.-%d %H:%M:%S%z UTC")
                    current_time = datetime.now(timezone.utc)
                    waiting_time = max(self.RETRY_DELAY_SEC, (next_access_time_dt - current_time).total_seconds() + 1)
                except Exception:
                    waiting_time = attempt * self.RETRY_DELAY_SEC
            else:
                waiting_time = attempt * self.RETRY_DELAY_SEC
            logger.info(f"Retrying (attempt {attempt}/{max_retries}) - waiting {waiting_time:.0f}s before retrying...")
            time.sleep(waiting_time)
            continue

        raise GenericMeteofranceApiError(f"Failed to get a successful response from API after {attempt} retries")

    def _connect(self):
        """(Protected)
        Connect to the Meteo-France API.

        Note:
        If the API key is provided, it is used to authenticate the user.
        If the token is provided, it is used to authenticate the user.
        If the application ID is provided, a token is requested from the API.
        """
        if self._api_key is None and self._token is None:
            if self._application_id is None:
                raise ValueError("api_key or token or application_id must be provided")

            # Connection with application_id
            self._token = self._get_token()

        if self._api_key is not None:
            logger.debug("using api key")

            # Connection with api_key
            self._session.headers.update({"apikey": self._api_key})

        else:
            logger.debug("using token")

            # Connection with token
            self._session.headers.update({"Authorization": f"Bearer {self._token}"})

    def _get_token(self) -> str:
        """(Protected)
        Request a token from the Meteo-France API.

        The token lasts 1 hour, and is used to authenticate the user.
        If a new token is requested before the previous one expires, the previous one is invalidated.
        A local cache is used to avoid requesting a new token at each run of the script.

        Rerturns:
            A JWT.
        """
        if self._token_expired is False and self._token is not None:
            # Use cached token
            token: str = self._token

        elif self._token_expired is True and self._application_id is None:
            # Can do nothing
            raise ValueError("The 'application_id' is unknown, can't get a new token")

        else:
            # Retrieve a new token

            # Seems useless (TODO remove if it's True):
            # params: dict[str, str] = {"grant_type": "client_credentials"}
            headers: dict[str, str] = {"Authorization": "Basic " + str(self._application_id)}

            resp: Response = requests.post(
                self.TOKEN_URL,
                # params=params,
                headers=headers,
                timeout=self.GET_TOKEN_TIMEOUT_SEC,
                verify=self._verify,
            )
            token = resp.json()["access_token"]

        return token

    @staticmethod
    def _is_order_production_failure(response: Response) -> bool:
        """Check whether a 500 response means that an asynchronous order could not be produced.

        DPClim answers 500 with the message "production en échec" when the requested period contains no data
        (e.g. the station was inactive). The accent may be JSON-escaped, so the accented letter is not matched.
        """
        text = response.text.lower()
        return "production en" in text and "chec" in text

    def _is_token_expired(self, response: Response) -> bool:
        """(Protected)
        Check if the token is expired.

        Args:
            response: A request's response from the API.

        Returns:
            True if the token is expired, False otherwise.
        """
        result: bool = False

        if response.status_code == HttpStatus.UNAUTHORIZED and "application/json" in response.headers["Content-Type"]:
            error: str = response.json()["code"]

            if error == self.INVALID_JWT_ERROR_CODE:
                result = True
                self._token_expired = True

        return result
