<?php

declare(strict_types=1);

namespace App\Http;

use Psr\Http\Message\ResponseFactoryInterface;
use Psr\Http\Message\ResponseInterface;
use Psr\Http\Message\ServerRequestInterface;
use Psr\Http\Server\MiddlewareInterface;
use Psr\Http\Server\RequestHandlerInterface;
use Slim\Exception\HttpMethodNotAllowedException;
use Slim\Exception\HttpNotFoundException;

/** Trasforma le eccezioni in risposte JSON con lo stesso formato di FastAPI. */
final class ErrorMiddleware implements MiddlewareInterface
{
    public function __construct(private readonly ResponseFactoryInterface $responses)
    {
    }

    public function process(ServerRequestInterface $request, RequestHandlerInterface $handler): ResponseInterface
    {
        try {
            return $handler->handle($request);
        } catch (HttpError $error) {
            return Json::respond($this->responses->createResponse(), ['detail' => $error->detail], $error->status);
        } catch (ValidationError $error) {
            return Json::respond($this->responses->createResponse(), ['detail' => $error->errors], 422);
        } catch (HttpNotFoundException) {
            return Json::respond($this->responses->createResponse(), ['detail' => 'Not Found'], 404);
        } catch (HttpMethodNotAllowedException $error) {
            return Json::respond($this->responses->createResponse(), ['detail' => 'Method Not Allowed'], 405)
                ->withHeader('Allow', implode(', ', $error->getAllowedMethods()));
        } catch (\Throwable $error) {
            error_log(sprintf('[confetture] %s: %s in %s:%d', $error::class, $error->getMessage(), $error->getFile(), $error->getLine()));

            return Json::respond($this->responses->createResponse(), ['detail' => 'Internal Server Error'], 500);
        }
    }
}
